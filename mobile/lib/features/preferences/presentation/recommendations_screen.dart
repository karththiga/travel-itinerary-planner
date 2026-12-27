import 'dart:async';
import 'dart:math';

import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../../core/theme/explore_lanka_theme.dart';
import '../../attractions/data/attraction.dart';
import '../../assistant/data/assistant_repository.dart';
import '../../assistant/presentation/explanation_sheet.dart';
import '../../attractions/presentation/attraction_card.dart';
import '../data/trip_planning_repository.dart';
import 'dislike_reason_sheet.dart';
import 'itinerary_preview_screen.dart';

class RecommendationsScreen extends StatefulWidget {
  const RecommendationsScreen({
    super.key,
    required this.preferences,
    required this.repository,
    required this.bookmarks,
    required this.onToggleSaved,
    required this.onOpen,
    required this.onSaveTrip,
    this.assistant,
    this.loadTripStops,
  });

  final TripPreferences preferences;
  final TripPlanningRepository repository;
  final ValueListenable<Set<String>?> bookmarks;
  final ValueChanged<String> onToggleSaved;
  final ValueChanged<Attraction> onOpen;
  final Future<void> Function(TripPreferences, List<Attraction>) onSaveTrip;

  /// Travel assistant (ASSIST-01): explains suggestions and answers questions about the trip.
  final AssistantRepository? assistant;

  /// Attraction ids in the traveller's saved trips, newest trip first. With the bookmarks and
  /// the places rated here, they are sent as anchors for the location features (REC-04).
  final Future<List<String>> Function()? loadTripStops;

  @override
  State<RecommendationsScreen> createState() => _RecommendationsScreenState();
}

/// The most anchor places one recommendation request sends (the server accepts 50).
const maxAnchors = 50;

String _newSessionId() {
  final random = Random.secure();
  return List.generate(16, (_) => random.nextInt(16).toRadixString(16)).join();
}

class _RecommendationsScreenState extends State<RecommendationsScreen> {
  /// Groups this visit's feedback as one traveller session for model training.
  final _sessionId = _newSessionId();
  final _excluded = <String>{};

  /// Thumbs-up or thumbs-down per attraction in this session (REC-04 explicit feedback).
  final _ratings = <String, RecommendationAction>{};
  List<Recommendation> _items = [];
  List<String>? _tripStops;
  bool _loading = false;
  bool _routing = false;
  String? _error;
  String? _refreshMessage;
  bool _regenerating = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load({bool regenerate = false}) async {
    final previous = regenerate
        ? _items.map((item) => item.attraction.id).toSet()
        : <String>{};
    setState(() {
      _loading = true;
      _regenerating = regenerate;
      _error = null;
      _refreshMessage = null;
    });
    try {
      final items = await widget.repository.recommend(
        widget.preferences,
        excluded: _excluded.toList(),
        previous: previous.toList(),
        anchors: await _anchors(),
      );
      if (!mounted) return;
      final newCount = items
          .where((item) => !previous.contains(item.attraction.id))
          .length;
      setState(() {
        _items = items;
        if (regenerate) {
          _refreshMessage = newCount == 0
              ? 'No new attractions match these preferences. Try changing your interests or budget.'
              : 'Added $newCount new ${newCount == 1 ? 'suggestion' : 'suggestions'}.';
        }
      });
    } catch (error) {
      if (mounted) {
        setState(
          () => _error = error is TripPlanningException
              ? error.message
              : 'Could not load recommendations. Please try again.',
        );
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  /// Up to [maxAnchors] places the trip is built around, most telling first: cards liked or marked
  /// "Already visited" here, then bookmarked attractions, then saved-trip stops. Removed cards and
  /// other thumbs-down reasons are left out. Trips load once; if they fail, they are skipped.
  Future<List<String>> _anchors() async {
    final load = widget.loadTripStops;
    if (_tripStops == null && load != null) {
      try {
        _tripStops = await load().timeout(const Duration(seconds: 3));
      } catch (_) {
        _tripStops = const [];
      }
    }
    const kept = {RecommendationAction.like, RecommendationAction.visited};
    const prefix = 'attraction:';
    final anchors = <String>{
      for (final MapEntry(:key, :value) in _ratings.entries)
        if (kept.contains(value)) key,
      for (final key in widget.bookmarks.value ?? const <String>{})
        if (key.startsWith(prefix)) key.substring(prefix.length),
      ...?_tripStops,
    }..removeAll(_excluded);
    return anchors.where((id) => id.isNotEmpty).take(maxAnchors).toList();
  }

  void _sendFeedback(Map<String, RecommendationAction> actions) {
    unawaited(
      widget.repository.sendFeedback(widget.preferences, _sessionId, actions),
    );
  }

  void _rate(Recommendation item, RecommendationAction rating) {
    final id = item.attraction.id;
    if (_ratings[id] == rating) return;
    setState(() => _ratings[id] = rating);
    _sendFeedback({id: rating});
  }

  Future<void> _createRoute() async {
    final ids = _items.map((item) => item.attraction.id).toList();
    _sendFeedback({for (final id in ids) id: RecommendationAction.select});
    setState(() => _routing = true);
    try {
      final stops = await widget.repository.createRoute(ids);
      final itinerary = await widget.repository.itinerary(
        widget.preferences,
        stops.map((stop) => stop.id).toList(),
      );
      if (!mounted) return;
      Navigator.of(context).push(
        MaterialPageRoute<void>(
          builder: (context) => ItineraryPreviewScreen(
            preferences: widget.preferences,
            repository: widget.repository,
            stops: stops,
            itinerary: itinerary,
            onOpen: widget.onOpen,
            onSave: () => widget.onSaveTrip(widget.preferences, stops),
            assistant: widget.assistant,
          ),
        ),
      );
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            error is TripPlanningException
                ? error.message
                : 'Could not create your route. Please try again.',
          ),
        ),
      );
    } finally {
      if (mounted) setState(() => _routing = false);
    }
  }

  void _explain(Recommendation item) {
    final place = item.attraction;
    showExplanationSheet(
      context,
      name: place.name,
      load: () => widget.assistant!.explain(
        attractionId: place.id,
        name: place.name,
        preferences: widget.preferences,
        reasons: [
          if (item.matches.isNotEmpty &&
              !item.reasons.any((reason) => reason.startsWith('Matches your')))
            'Matches your ${item.matches.join(' and ')} ${item.matches.length == 1 ? 'interest' : 'interests'}',
          ...item.reasons.where(
            (reason) => !(item.context?.reasons.contains(reason) ?? false),
          ),
        ],
        notes: item.context?.reasons ?? const [],
        discovery: item.discovery,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final preferences = widget.preferences;
    final busy = _loading || _routing;
    return Theme(
      data: buildTripPlanningTheme(),
      child: Scaffold(
        appBar: AppBar(
          title: const Text(
            'Recommended for You',
            style: TextStyle(fontWeight: FontWeight.w700),
          ),
        ),
        body: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 960),
            child: ListView(
              padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
              children: [
                const Text(
                  'Discover attractions selected around your interests, budget and travel duration.',
                  style: TextStyle(color: Color(0xFFCCCCCC), fontSize: 16),
                ),
                const SizedBox(height: 12),
                Wrap(
                  spacing: 8,
                  runSpacing: 6,
                  children: [
                    for (final label in [
                      ...preferences.interests,
                      '${preferences.tripDays} ${preferences.tripDays == 1 ? 'Day' : 'Days'}',
                      'LKR ${preferences.budget.toStringAsFixed(2)}',
                      if (preferences.startDate case final date?)
                        'From ${isoDate(date)}',
                      if (preferences.groupSize case final size?)
                        '$size ${size == 1 ? 'traveller' : 'travellers'}',
                    ])
                      DecoratedBox(
                        decoration: BoxDecoration(
                          color: const Color(0xFF292929),
                          borderRadius: BorderRadius.circular(20),
                        ),
                        child: Padding(
                          padding: const EdgeInsets.symmetric(
                            horizontal: 10,
                            vertical: 4,
                          ),
                          child: Text(label),
                        ),
                      ),
                  ],
                ),
                const SizedBox(height: 16),
                if (busy) const LinearProgressIndicator(),
                if (_error case final message?)
                  ListTile(
                    contentPadding: EdgeInsets.zero,
                    title: Text(message),
                    trailing: TextButton(
                      onPressed: busy
                          ? null
                          : () => _load(regenerate: _regenerating),
                      child: const Text('Retry'),
                    ),
                  )
                else if (!_loading && _items.isEmpty)
                  const Padding(
                    padding: EdgeInsets.symmetric(vertical: 16),
                    child: Text(
                      'No suggestions available. Go back to change your preferences or regenerate suggestions.',
                    ),
                  ),
                for (final item in _items)
                  ValueListenableBuilder(
                    valueListenable: widget.bookmarks,
                    builder: (context, bookmarks, child) => _RecommendationCard(
                      item: item,
                      saved:
                          bookmarks?.contains(item.attraction.bookmarkKey) ??
                          false,
                      onSave: () {
                        if (!(bookmarks?.contains(
                              item.attraction.bookmarkKey,
                            ) ??
                            false)) {
                          _sendFeedback({
                            item.attraction.id: RecommendationAction.bookmark,
                          });
                        }
                        widget.onToggleSaved(item.attraction.bookmarkKey);
                      },
                      onOpen: () => widget.onOpen(item.attraction),
                      rating: _ratings[item.attraction.id],
                      onRate: (rating) => _rate(item, rating),
                      onExplain: widget.assistant == null
                          ? null
                          : () => _explain(item),
                      onRemove: busy
                          ? null
                          : () => setState(() {
                              _sendFeedback({
                                item.attraction.id: RecommendationAction.remove,
                              });
                              _refreshMessage = null;
                              _excluded.add(item.attraction.id);
                              _items.remove(item);
                            }),
                    ),
                  ),
                if (_items.any((item) => item.context?.weather != null))
                  const _WeatherCredit(),
                if ((!_loading || _regenerating) && _error == null)
                  OutlinedButton.icon(
                    onPressed: busy ? null : () => _load(regenerate: true),
                    icon: const Icon(Icons.refresh),
                    label: Text(
                      _loading ? 'Regenerating…' : 'Regenerate suggestions',
                    ),
                  ),
                if (_refreshMessage case final message?)
                  Semantics(
                    liveRegion: true,
                    child: Padding(
                      padding: const EdgeInsets.only(top: 8),
                      child: Text(message),
                    ),
                  ),
                const SizedBox(height: 12),
                FilledButton(
                  onPressed: busy || _items.isEmpty ? null : _createRoute,
                  style: FilledButton.styleFrom(
                    minimumSize: const Size.fromHeight(54),
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(14),
                    ),
                  ),
                  child: const Text('Create My Travel Route'),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _RecommendationCard extends StatelessWidget {
  const _RecommendationCard({
    required this.item,
    required this.saved,
    required this.onSave,
    required this.onOpen,
    required this.onRemove,
    required this.onRate,
    this.rating,
    this.onExplain,
  });

  final Recommendation item;
  final bool saved;
  final VoidCallback onSave;
  final VoidCallback onOpen;
  final VoidCallback? onRemove;
  final VoidCallback? onExplain;

  /// The traveller's thumbs-up ([RecommendationAction.like]) or thumbs-down
  /// reason (one of [dislikeReasons]) for this suggestion, if any.
  final RecommendationAction? rating;
  final ValueChanged<RecommendationAction> onRate;

  @override
  Widget build(BuildContext context) {
    final place = item.attraction;
    final theme = Theme.of(context);
    final context_ = item.context;
    final notes = context_?.reasons ?? const <String>[];
    return Card(
      margin: const EdgeInsets.only(bottom: 14),
      color: theme.colorScheme.surface,
      elevation: 0,
      clipBehavior: Clip.antiAlias,
      shape: RoundedRectangleBorder(
        side: const BorderSide(color: Color(0xFF383838)),
        borderRadius: BorderRadius.circular(20),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Stack(
            children: [
              AspectRatio(
                aspectRatio: 16 / 9,
                child: AttractionPhoto(place: place),
              ),
              Positioned(
                top: 10,
                right: 10,
                child: IconButton.filled(
                  tooltip: saved ? 'Remove from Saved' : 'Save attraction',
                  style: IconButton.styleFrom(
                    backgroundColor: const Color(0xDD171717),
                    foregroundColor: Colors.white,
                  ),
                  onPressed: onSave,
                  icon: Icon(saved ? Icons.bookmark : Icons.bookmark_border),
                ),
              ),
            ],
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(14, 14, 14, 8),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  place.name,
                  style: theme.textTheme.titleLarge?.copyWith(
                    fontWeight: FontWeight.w700,
                  ),
                ),
                const SizedBox(height: 5),
                Text(
                  [
                    place.category,
                    'Entry · ${place.admissionLabel}',
                  ].where((part) => part.isNotEmpty).join('  •  '),
                  style: TextStyle(color: theme.colorScheme.onSurfaceVariant),
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Icon(
                      item.discovery
                          ? Icons.eco_outlined
                          : Icons.auto_awesome_outlined,
                      size: 19,
                      color: item.discovery
                          ? const Color(0xFF70CF98)
                          : exploreOrange,
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        [
                          'Matches your ${item.matches.join(' and ').toLowerCase()} ${item.matches.length == 1 ? 'interest' : 'interests'}',
                          if (item.discovery) 'Lesser-known destination',
                          // Model explanations beyond the interest match, e.g. a similar description.
                          ...item.reasons.where(
                            (reason) =>
                                !reason.startsWith('Matches your') &&
                                !notes.contains(reason),
                          ),
                        ].join(' · '),
                      ),
                    ),
                  ],
                ),
                if (context_ != null &&
                    (context_.uncertain || context_.weather != null)) ...[
                  const SizedBox(height: 10),
                  Wrap(
                    spacing: 8,
                    runSpacing: 6,
                    children: [
                      if (context_.uncertain)
                        const _ContextChip(
                          icon: Icons.help_outline,
                          label: 'Uncertain fit',
                          color: Color(0xFFE8C15A),
                        ),
                      if (context_.weather case final weather?)
                        _ContextChip(
                          icon: weather.maxRainProbability >= 60
                              ? Icons.umbrella_outlined
                              : Icons.wb_sunny_outlined,
                          label: [
                            'Rain ${weather.maxRainProbability}%',
                            if (weather.temperatureMax case final t?)
                              '${t.round()}°C',
                          ].join(' · '),
                          color: weather.maxRainProbability >= 60
                              ? const Color(0xFF7FB3F0)
                              : const Color(0xFFCCCCCC),
                        ),
                    ],
                  ),
                ],
                for (final note in notes.where(
                  (note) => note != 'Uncertain fit',
                ))
                  Padding(
                    padding: const EdgeInsets.only(top: 8),
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Icon(
                          Icons.info_outline,
                          size: 17,
                          color: theme.colorScheme.onSurfaceVariant,
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            note,
                            style: TextStyle(
                              color: theme.colorScheme.onSurfaceVariant,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                const SizedBox(height: 6),
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        rating == null
                            ? 'Is this a good suggestion?'
                            : 'Thanks for your feedback',
                        style: TextStyle(
                          color: theme.colorScheme.onSurfaceVariant,
                        ),
                      ),
                    ),
                    IconButton(
                      tooltip: 'Good suggestion',
                      isSelected: rating == RecommendationAction.like,
                      onPressed: () => onRate(RecommendationAction.like),
                      icon: const Icon(Icons.thumb_up_outlined),
                      selectedIcon: const Icon(
                        Icons.thumb_up,
                        color: Color(0xFF70CF98),
                      ),
                    ),
                    IconButton(
                      tooltip: 'Not for me',
                      isSelected: dislikeReasons.contains(rating),
                      onPressed: () async {
                        final reason = await showDislikeReasonSheet(context);
                        if (reason != null) onRate(reason);
                      },
                      icon: const Icon(Icons.thumb_down_outlined),
                      selectedIcon: const Icon(
                        Icons.thumb_down,
                        color: exploreOrange,
                      ),
                    ),
                  ],
                ),
                Wrap(
                  spacing: 8,
                  children: [
                    TextButton(
                      onPressed: onOpen,
                      child: const Text('View details'),
                    ),
                    if (onExplain case final explain?)
                      TextButton.icon(
                        onPressed: explain,
                        icon: const Icon(Icons.lightbulb_outline, size: 18),
                        label: const Text('Why this?'),
                      ),
                    TextButton(
                      onPressed: onRemove,
                      child: const Text('Remove suggestion'),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _ContextChip extends StatelessWidget {
  const _ContextChip({
    required this.icon,
    required this.label,
    required this.color,
  });

  final IconData icon;
  final String label;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: BoxDecoration(
        border: Border.all(color: color.withValues(alpha: 0.6)),
        borderRadius: BorderRadius.circular(20),
      ),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 16, color: color),
            const SizedBox(width: 6),
            Text(label, style: TextStyle(color: color)),
          ],
        ),
      ),
    );
  }
}

/// Open-Meteo requires attribution wherever its forecasts appear (CC BY 4.0).
class _WeatherCredit extends StatelessWidget {
  const _WeatherCredit();

  static final _uri = Uri.parse('https://open-meteo.com/');

  @override
  Widget build(BuildContext context) {
    return Align(
      alignment: Alignment.centerLeft,
      child: TextButton(
        onPressed: () => launchUrl(_uri, mode: LaunchMode.externalApplication),
        style: TextButton.styleFrom(padding: EdgeInsets.zero),
        child: const Text(
          'Weather data by Open-Meteo.com',
          style: TextStyle(fontSize: 12, decoration: TextDecoration.underline),
        ),
      ),
    );
  }
}
