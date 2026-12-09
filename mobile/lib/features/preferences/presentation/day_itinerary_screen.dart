import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../../../core/theme/explore_lanka_theme.dart';
import '../../attractions/data/attraction.dart';
import '../../attractions/presentation/attraction_card.dart';
import '../../auth/data/auth_repository.dart';
import '../data/saved_trip_repository.dart';
import '../data/travel_day.dart';
import '../data/trip_planning_repository.dart';
import 'day_route_map_screen.dart';
import 'plan_change_sheet.dart';

class DayItineraryScreen extends StatefulWidget {
  const DayItineraryScreen({
    super.key,
    required this.days,
    required this.repository,
    required this.transport,
    required this.tripDays,
    required this.initialDay,
    required this.onOpen,
    this.itinerary,
    this.trip,
    this.savedTrips,
    this.onTripChanged,
  });

  final List<TravelDay> days;
  final TripPlanningRepository repository;
  final String transport;
  final int tripDays;
  final int initialDay;
  final ValueChanged<Attraction> onOpen;

  /// Server plan, for the lunch window; the visit times are in [days].
  final Itinerary? itinerary;

  /// With a saved trip and its repository, the screen follows the trip: visits can be marked done
  /// or skipped, and the plan can be checked for disruptions and repaired (ADAPT-01).
  final SavedTrip? trip;
  final SavedTripRepository? savedTrips;
  final ValueChanged<SavedTrip>? onTripChanged;

  @override
  State<DayItineraryScreen> createState() => _DayItineraryScreenState();
}

class _DayItineraryScreenState extends State<DayItineraryScreen> {
  static const _tabWidth = 112.0;
  late int _selected = widget.initialDay;
  late SavedTrip? _trip = widget.trip;
  bool _busy = false;
  late final _tabs = ScrollController(
    initialScrollOffset: math.max(0, _selected - 2) * _tabWidth,
  );
  final _timeline = ScrollController();

  @override
  void dispose() {
    _tabs.dispose();
    _timeline.dispose();
    super.dispose();
  }

  bool get _following => _trip != null && widget.savedTrips != null;

  List<TravelDay> get _days {
    final trip = _trip;
    if (trip?.itinerary case final plan? when _following) {
      return TravelDay.fromItinerary(plan, trip!.stops);
    }
    return widget.days;
  }

  Itinerary? get _plan => _trip?.itinerary ?? widget.itinerary;

  void _updated(SavedTrip trip) {
    setState(() => _trip = trip);
    widget.onTripChanged?.call(trip);
  }

  void _message(String text) {
    final messenger = ScaffoldMessenger.of(context);
    messenger.hideCurrentSnackBar();
    messenger.showSnackBar(SnackBar(content: Text(text)));
  }

  Future<void> _run(Future<void> Function() action) async {
    setState(() => _busy = true);
    try {
      await action();
    } on AuthException catch (error) {
      if (mounted) _message(error.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _setStatus(ItineraryActivity visit, VisitStatus status) =>
      _run(() async {
        final trip = await widget.savedTrips!.setStatus(
          _trip!.id,
          visit.id,
          status,
        );
        if (mounted) _updated(trip);
      });

  Future<void> _check() async {
    TripCheck? check;
    await _run(() async {
      final (trip, result) = await widget.savedTrips!.check(_trip!.id);
      if (!mounted) return;
      _updated(trip);
      check = result;
    });
    final proposal = check?.proposal;
    if (!mounted || check == null) return;
    if (proposal == null) {
      _message('No disruptions found. Your plan still works.');
      return;
    }
    // The sheet is shown outside _run, so no progress bar runs while the traveller decides.
    final accept = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (context) => PlanChangeSheet(check: check!),
    );
    if (accept != true || !mounted) return;
    await _run(() async {
      final updated = await widget.savedTrips!.accept(_trip!.id, proposal.id);
      if (!mounted) return;
      _updated(updated);
      _message('Plan updated.');
    });
  }

  @override
  Widget build(BuildContext context) {
    final days = _days;
    final day = _selected <= days.length
        ? days[_selected - 1]
        : TravelDay(_selected, const []);
    final entries = day.schedule == null
        ? _schedule(day.stops)
        : _serverSchedule(day.schedule!, _plan);
    final mappedStops = day.stops.where(_hasCoordinates).toList();
    return Theme(
      data: buildTripPlanningTheme(),
      child: Scaffold(
        appBar: AppBar(
          title: const Text(
            'My Itinerary',
            style: TextStyle(fontWeight: FontWeight.w700),
          ),
          actions: [
            if (_following)
              IconButton(
                tooltip: 'Check for changes',
                onPressed: _busy ? null : _check,
                icon: const Icon(Icons.sync),
              ),
          ],
          bottom: _busy
              ? const PreferredSize(
                  preferredSize: Size.fromHeight(4),
                  child: LinearProgressIndicator(),
                )
              : null,
        ),
        body: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 960),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                SizedBox(
                  height: 58,
                  child: ListView.builder(
                    controller: _tabs,
                    scrollDirection: Axis.horizontal,
                    padding: const EdgeInsets.symmetric(horizontal: 16),
                    itemExtent: _tabWidth,
                    itemCount: math.max(widget.tripDays, days.length),
                    itemBuilder: (context, index) {
                      final number = index + 1;
                      final selected = number == _selected;
                      return Padding(
                        padding: const EdgeInsets.only(right: 8),
                        child: Semantics(
                          selected: selected,
                          child: TextButton(
                            onPressed: () {
                              setState(() => _selected = number);
                              _timeline.jumpTo(0);
                            },
                            style: TextButton.styleFrom(
                              foregroundColor: selected
                                  ? const Color(0xFF301407)
                                  : const Color(0xFFECECEC),
                              backgroundColor: selected
                                  ? exploreOrange
                                  : Colors.transparent,
                              padding: const EdgeInsets.symmetric(
                                horizontal: 8,
                              ),
                            ),
                            child: Text(
                              'Day $number',
                              textAlign: TextAlign.center,
                            ),
                          ),
                        ),
                      );
                    },
                  ),
                ),
                Expanded(
                  child: ListView(
                    controller: _timeline,
                    padding: const EdgeInsets.fromLTRB(16, 20, 16, 24),
                    children: [
                      Text(
                        entries.isEmpty ? 'Free day' : day.theme,
                        style: const TextStyle(
                          fontSize: 21,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                      const SizedBox(height: 20),
                      if (entries.isEmpty)
                        const Text('No attractions scheduled for this day.'),
                      for (final (index, entry) in entries.indexed)
                        _TimelineRow(
                          number: index + 1,
                          last: index == entries.length - 1,
                          entry: entry,
                          onOpen: widget.onOpen,
                          onStatus: _following && !_busy ? _setStatus : null,
                        ),
                      const SizedBox(height: 12),
                      const Text(
                        'Daily summary',
                        style: TextStyle(
                          fontSize: 19,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                      const SizedBox(height: 8),
                      Text('Attractions: ${day.stops.length}'),
                      if (entries.any((entry) => entry.stop == null))
                        const Text('Includes a suggested lunch break'),
                      const SizedBox(height: 20),
                      if (mappedStops.isNotEmpty)
                        FilledButton(
                          onPressed: () => Navigator.of(context).push(
                            MaterialPageRoute<void>(
                              builder: (context) => DayRouteMapScreen(
                                day: day,
                                stops: mappedStops,
                                repository: widget.repository,
                                transport: widget.transport,
                                onOpen: widget.onOpen,
                              ),
                            ),
                          ),
                          style: FilledButton.styleFrom(
                            minimumSize: const Size.fromHeight(54),
                            shape: RoundedRectangleBorder(
                              borderRadius: BorderRadius.circular(14),
                            ),
                          ),
                          child: const Text('View Route on Map'),
                        ),
                      if (entries.isNotEmpty) ...[
                        const SizedBox(height: 14),
                        Text(
                          day.schedule == null
                              ? 'Suggested schedule. Check travel times and opening hours before visiting.'
                              : 'Times include travel${_plan?.roadTimes == true ? ' by road' : ' (estimated)'}. Check opening hours before visiting.',
                          textAlign: TextAlign.center,
                          style: TextStyle(color: Color(0xFFCCCCCC)),
                        ),
                      ],
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

typedef _Entry = ({int minute, Attraction? stop, ItineraryActivity? visit});

/// Server visit times, with lunch shown between the last morning and first afternoon visit.
List<_Entry> _serverSchedule(List<ScheduledVisit> visits, Itinerary? plan) {
  final lunchStart = plan?.lunchStart ?? 12 * 60 + 30;
  final lunchEnd = plan?.lunchEnd ?? 13 * 60 + 30;
  final entries = <_Entry>[];
  var lunchAdded = false;
  for (final (index, scheduled) in visits.indexed) {
    final visit = scheduled.activity;
    if (!lunchAdded &&
        index > 0 &&
        visits[index - 1].activity.end <= lunchStart &&
        visit.start >= lunchEnd) {
      entries.add((minute: lunchStart, stop: null, visit: null));
      lunchAdded = true;
    }
    entries.add((minute: visit.start, stop: scheduled.place, visit: visit));
  }
  return entries;
}

List<_Entry> _schedule(List<Attraction> stops) {
  const noon = 12 * 60;
  var minute = 8 * 60 + 30;
  var lunchAdded = false;
  final entries = <_Entry>[];
  for (final (index, stop) in stops.indexed) {
    final duration = stop.estimatedVisitDuration > 0
        ? stop.estimatedVisitDuration
        : 90;
    if (!lunchAdded &&
        index > 0 &&
        (minute >= noon || (minute >= 11 * 60 && minute + duration >= noon))) {
      final lunchStart = math.max(minute, noon);
      entries.add((minute: lunchStart, stop: null, visit: null));
      minute = lunchStart + 60;
      lunchAdded = true;
    }
    entries.add((minute: minute, stop: stop, visit: null));
    minute += duration + 30;
  }
  return entries;
}

class _TimelineRow extends StatelessWidget {
  const _TimelineRow({
    required this.number,
    required this.last,
    required this.entry,
    required this.onOpen,
    this.onStatus,
  });

  final int number;
  final bool last;
  final _Entry entry;
  final ValueChanged<Attraction> onOpen;
  final void Function(ItineraryActivity, VisitStatus)? onStatus;

  @override
  Widget build(BuildContext context) {
    final stop = entry.stop;
    final visit = entry.visit;
    final time = entry.minute < 24 * 60
        ? MaterialLocalizations.of(context).formatTimeOfDay(
            TimeOfDay(hour: entry.minute ~/ 60, minute: entry.minute % 60),
            alwaysUse24HourFormat: MediaQuery.alwaysUse24HourFormatOf(context),
          )
        : 'Time to confirm';
    final theme = Theme.of(context);
    final content = Padding(
      padding: const EdgeInsets.fromLTRB(36, 0, 0, 20),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            '$time — ${stop?.name ?? 'Lunch break'}',
            style: theme.textTheme.titleMedium?.copyWith(
              fontWeight: FontWeight.w700,
              decoration: visit?.status == VisitStatus.skipped
                  ? TextDecoration.lineThrough
                  : null,
            ),
          ),
          if (visit != null &&
              (visit.travelMinutes != null ||
                  visit.late ||
                  visit.replacement ||
                  visit.status != VisitStatus.planned ||
                  onStatus != null)) ...[
            const SizedBox(height: 6),
            Wrap(
              spacing: 8,
              runSpacing: 4,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                if (visit.travelMinutes case final minutes? when minutes > 0)
                  Text(
                    '$minutes min travel',
                    style: TextStyle(color: theme.colorScheme.onSurfaceVariant),
                  ),
                if (visit.late)
                  const Text(
                    'May run past closing',
                    style: TextStyle(color: Color(0xFFE8C15A)),
                  ),
                if (visit.replacement)
                  const Text(
                    'Replacement',
                    style: TextStyle(color: Color(0xFF70CF98)),
                  ),
                if (onStatus case final update?)
                  PopupMenuButton<VisitStatus>(
                    tooltip: 'Update ${stop?.name ?? 'visit'}',
                    onSelected: (status) => update(visit, status),
                    itemBuilder: (context) => [
                      for (final status in VisitStatus.values)
                        if (status != visit.status)
                          PopupMenuItem(
                            value: status,
                            child: Text('Mark ${status.label.toLowerCase()}'),
                          ),
                    ],
                    child: Chip(
                      avatar: Icon(_statusIcon(visit.status), size: 16),
                      label: Text(visit.status.label),
                      visualDensity: VisualDensity.compact,
                    ),
                  )
                else if (visit.status != VisitStatus.planned)
                  Chip(
                    avatar: Icon(_statusIcon(visit.status), size: 16),
                    label: Text(visit.status.label),
                    visualDensity: VisualDensity.compact,
                  ),
              ],
            ),
          ],
          const SizedBox(height: 5),
          Text(
            stop == null
                ? 'Suggested meal and rest period'
                : [
                    if (stop.visitDuration case final duration?)
                      'Estimated visit: $duration',
                    'Entry · ${stop.admissionLabel}',
                  ].join('  •  '),
            style: TextStyle(color: theme.colorScheme.onSurfaceVariant),
          ),
          if (stop != null) ...[
            const SizedBox(height: 8),
            ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 320),
              child: AspectRatio(
                aspectRatio: 16 / 9,
                child: AttractionPhoto(place: stop),
              ),
            ),
          ],
        ],
      ),
    );
    return Stack(
      children: [
        if (!last)
          const Positioned(
            top: 27,
            bottom: 4,
            left: 9,
            child: SizedBox(
              width: 2,
              child: ColoredBox(color: Color(0xFF343434)),
            ),
          ),
        Positioned(
          top: 0,
          left: 0,
          width: 22,
          child: Text(
            '$number',
            textAlign: TextAlign.center,
            style: theme.textTheme.titleMedium,
          ),
        ),
        if (stop == null)
          content
        else
          InkWell(onTap: () => onOpen(stop), child: content),
      ],
    );
  }
}

IconData _statusIcon(VisitStatus status) => switch (status) {
  VisitStatus.planned => Icons.schedule,
  VisitStatus.inProgress => Icons.directions_walk,
  VisitStatus.completed => Icons.check_circle_outline,
  VisitStatus.skipped => Icons.remove_circle_outline,
};

bool _hasCoordinates(Attraction stop) =>
    stop.latitude.isFinite &&
    stop.latitude.abs() <= 90 &&
    stop.longitude.isFinite &&
    stop.longitude.abs() <= 180 &&
    (stop.latitude != 0 || stop.longitude != 0);
