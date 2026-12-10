import 'package:flutter/material.dart';

import '../../bookings/data/booking_repository.dart';
import '../../bookings/presentation/booking_scope.dart';
import '../../bookings/presentation/booking_screen.dart';

import '../../../core/theme/explore_lanka_theme.dart';
import '../../assistant/data/assistant_repository.dart';
import '../../assistant/presentation/assistant_screen.dart';
import '../../attractions/data/attraction.dart';
import '../../auth/data/auth_repository.dart';
import '../data/saved_trip_repository.dart';
import '../data/travel_day.dart';
import '../data/trip_planning_repository.dart';
import 'day_itinerary_screen.dart';

const _routeNote =
    'Suggested order based on straight-line distance. Check travel times and opening hours before leaving.';
const _scheduleNote =
    'Times include travel between stops and a lunch break. Check opening hours before leaving.';
const _optimizedNote =
    'Days are planned to keep travel short and fit opening hours. Times include travel between stops and a lunch break.';

class ItineraryPreviewScreen extends StatefulWidget {
  const ItineraryPreviewScreen({
    super.key,
    required this.preferences,
    required this.repository,
    required this.stops,
    required this.onOpen,
    this.onSave,
    this.itinerary,
    this.trip,
    this.savedTrips,
    this.assistant,
  });

  final TripPreferences preferences;
  final TripPlanningRepository repository;
  final List<Attraction> stops;
  final ValueChanged<Attraction> onOpen;
  final Future<void> Function()? onSave;

  /// Server plan with visit times (ADAPT-01); without it the app splits the stops itself.
  final Itinerary? itinerary;

  /// A saved trip, which can be followed day by day and repaired.
  final SavedTrip? trip;
  final SavedTripRepository? savedTrips;

  /// Travel assistant (ASSIST-01) for questions about this trip.
  final AssistantRepository? assistant;

  @override
  State<ItineraryPreviewScreen> createState() => _ItineraryPreviewScreenState();
}

class _ItineraryPreviewScreenState extends State<ItineraryPreviewScreen> {
  late SavedTrip? _trip = widget.trip;
  bool _starting = false;

  TripPreferences get preferences => _trip?.preferences ?? widget.preferences;
  List<Attraction> get stops => _trip?.stops ?? widget.stops;
  Itinerary? get itinerary => _trip?.itinerary ?? widget.itinerary;

  List<TravelDay> get _days {
    if (itinerary case final plan?) return TravelDay.fromItinerary(plan, stops);
    final planned = TravelDay.split(stops, preferences.tripDays);
    return [
      ...planned,
      for (var day = planned.length + 1; day <= preferences.tripDays; day++)
        TravelDay(day, const []),
    ];
  }

  void _showDays(int initialDay, {bool follow = false}) {
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (context) => DayItineraryScreen(
          days: _days,
          repository: widget.repository,
          transport: preferences.transport,
          tripDays: _days.length,
          initialDay: initialDay,
          onOpen: widget.onOpen,
          itinerary: itinerary,
          trip: follow ? _trip : null,
          savedTrips: follow ? widget.savedTrips : null,
          onTripChanged: (trip) {
            if (mounted) setState(() => _trip = trip);
          },
        ),
      ),
    );
  }

  /// Opens the trip in follow mode on today's day, asking for a start date first if needed.
  Future<void> _follow() async {
    var trip = _trip!;
    if (trip.itinerary?.dated != true) {
      final now = DateTime.now();
      final today = DateTime(now.year, now.month, now.day);
      final date = await showDatePicker(
        context: context,
        initialDate: today,
        firstDate: today,
        lastDate: today.add(const Duration(days: 365)),
        helpText: 'Trip start date',
      );
      if (date == null || !mounted) return;
      setState(() => _starting = true);
      try {
        trip = await widget.savedTrips!.setStartDate(trip.id, date);
        if (!mounted) return;
        setState(() => _trip = trip);
      } on AuthException catch (error) {
        if (mounted) {
          ScaffoldMessenger.of(context)
              .showSnackBar(SnackBar(content: Text(error.message)));
        }
        return;
      } finally {
        if (mounted) setState(() => _starting = false);
      }
    }
    final now = DateTime.now();
    final today = DateTime(now.year, now.month, now.day);
    final current = trip.itinerary!.days.firstWhere(
      (day) => day.date != null && !day.date!.isBefore(today),
      orElse: () => trip.itinerary!.days.first,
    );
    _showDays(current.number, follow: true);
  }

  void _ask(AssistantRepository assistant) {
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (context) => AssistantScreen(
          repository: assistant,
          trip: AssistantTrip(
            preferences: preferences,
            days: [
              for (final day in _days) [for (final stop in day.stops) stop.id],
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final bookings = BookingScope.maybeOf(context);
    final onSave = widget.onSave;
    final days = _days;
    final planned = days.where((day) => day.stops.isNotEmpty).toList();
    return Theme(
      data: buildTripPlanningTheme(),
      child: Scaffold(
        appBar: AppBar(
          actions: [
            if (widget.assistant case final assistant?)
              IconButton(
                tooltip: 'Ask about this trip',
                onPressed: () => _ask(assistant),
                icon: const Icon(Icons.chat_bubble_outline),
              ),
            if (onSave case final save?) _SaveTripButton(onSave: save),
          ],
          title: const Text(
            'Your Sri Lanka Adventure',
            style: TextStyle(fontWeight: FontWeight.w700),
          ),
        ),
        body: _ItineraryList(
          children: [
            Wrap(
              spacing: 8,
              runSpacing: 6,
              children: [
                for (final value in [
                  '${preferences.tripDays} ${preferences.tripDays == 1 ? 'Day' : 'Days'}',
                  preferences.transport,
                  preferences.interests.join(' + '),
                ])
                  DecoratedBox(
                    decoration: BoxDecoration(
                      color: const Color(0xFF292929),
                      borderRadius: BorderRadius.circular(20),
                    ),
                    child: Padding(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 12,
                        vertical: 6,
                      ),
                      child: Text(value),
                    ),
                  ),
              ],
            ),
            const SizedBox(height: 16),
            ClipRRect(
              borderRadius: BorderRadius.circular(20),
              child: AspectRatio(
                aspectRatio: 16 / 9,
                child: Image.asset(
                  'assets/images/ella.jpg',
                  fit: BoxFit.cover,
                  semanticLabel:
                      'Illustration of the Sri Lankan highlands near Ella',
                ),
              ),
            ),
            const SizedBox(height: 22),
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                _TripStat(preferences.tripDays, 'Days'),
                _TripStat(stops.length, 'Attractions'),
                _TripStat(preferences.interests.length, 'Interests'),
              ],
            ),
            const SizedBox(height: 24),
            const Text(
              'Your travel plan',
              style: TextStyle(fontWeight: FontWeight.w700, fontSize: 20),
            ),
            const SizedBox(height: 6),
            for (final day in days)
              if (day.stops.isEmpty)
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: const Icon(Icons.event_available_outlined),
                  onTap: () => _showDays(day.number),
                  trailing: const Icon(Icons.chevron_right),
                  title: Text('Day ${day.number} · Free day'),
                )
              else
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: const Icon(Icons.calendar_month_outlined),
                  title: Text(
                    day.title,
                    style: const TextStyle(fontWeight: FontWeight.w600),
                  ),
                  subtitle: Text(
                    day.stops.map((stop) => stop.name).join(' · '),
                  ),
                  trailing: const Icon(Icons.chevron_right),
                  onTap: () => _showDays(day.number),
                ),
            const SizedBox(height: 12),
            if (_trip != null && widget.savedTrips != null) ...[
              FilledButton.icon(
                onPressed: _starting || planned.isEmpty ? null : _follow,
                icon: const Icon(Icons.play_arrow_rounded),
                label: Text(
                  itinerary?.dated == true
                      ? 'Follow this trip'
                      : 'Start this trip',
                ),
                style: FilledButton.styleFrom(
                  minimumSize: const Size.fromHeight(54),
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(14),
                  ),
                ),
              ),
              const SizedBox(height: 8),
            ],
            FilledButton(
              onPressed: planned.isEmpty ? null : () => _showDays(1),
              style: FilledButton.styleFrom(
                minimumSize: const Size.fromHeight(54),
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(14),
                ),
              ),
              child: const Text('View Full Itinerary'),
            ),
            if (bookings != null && stops.isNotEmpty) ...[
              const SizedBox(height: 8),
              OutlinedButton(
                onPressed: () => Navigator.of(context).push(
                  MaterialPageRoute<void>(
                    builder: (_) => BookingScreen(
                      repository: bookings,
                      selection: BookingSelection(
                        stops.map((stop) => stop.id).toList(),
                        tripDays: preferences.tripDays,
                      ),
                      dayStops: {
                        for (final day in planned)
                          day.number: day.stops
                              .map((stop) => stop.name)
                              .toList(),
                      },
                      title: '${stops.first.name} itinerary',
                    ),
                  ),
                ),
                child: const Text('Book itinerary'),
              ),
            ],
            const SizedBox(height: 14),
            Text(
              switch (itinerary) {
                null => _routeNote,
                Itinerary(optimized: true) => _optimizedNote,
                _ => _scheduleNote,
              },
              textAlign: TextAlign.center,
              style: TextStyle(color: Color(0xFFCCCCCC)),
            ),
          ],
        ),
      ),
    );
  }
}

class _TripStat extends StatelessWidget {
  const _TripStat(this.value, this.label);

  final int value;
  final String label;

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: Column(
        children: [
          Text(
            '$value',
            style: const TextStyle(fontSize: 23, fontWeight: FontWeight.w700),
          ),
          Text(
            label,
            textAlign: TextAlign.center,
            style: const TextStyle(color: Color(0xFFCCCCCC)),
          ),
        ],
      ),
    );
  }
}

class _ItineraryList extends StatelessWidget {
  const _ItineraryList({required this.children});

  final List<Widget> children;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 960),
        child: ListView(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
          children: children,
        ),
      ),
    );
  }
}

class _SaveTripButton extends StatefulWidget {
  const _SaveTripButton({required this.onSave});

  final Future<void> Function() onSave;

  @override
  State<_SaveTripButton> createState() => _SaveTripButtonState();
}

class _SaveTripButtonState extends State<_SaveTripButton> {
  bool _saving = false;
  bool _saved = false;

  Future<void> _save() async {
    setState(() => _saving = true);
    try {
      await widget.onSave();
      if (!mounted) return;
      setState(() => _saved = true);
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Trip saved. Find it in Saved Trips.')),
      );
    } on AuthException catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(error.message)));
      }
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return IconButton(
      tooltip: _saved ? 'Trip saved' : 'Save trip',
      onPressed: _saving || _saved ? null : _save,
      icon: _saving
          ? const SizedBox.square(
              dimension: 20,
              child: CircularProgressIndicator(strokeWidth: 2),
            )
          : Icon(_saved ? Icons.bookmark : Icons.bookmark_outline),
    );
  }
}
