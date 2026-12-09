/// Server-side itinerary, active-trip statuses, and repair proposals (ADAPT-01).
library;

/// Where a visit stands while the trip is under way.
enum VisitStatus {
  planned('planned', 'Planned'),
  inProgress('in-progress', 'In progress'),
  completed('completed', 'Done'),
  skipped('skipped', 'Skipped');

  const VisitStatus(this.value, this.label);

  final String value;
  final String label;

  static VisitStatus parse(Object? value) => VisitStatus.values.firstWhere(
    (status) => status.value == value,
    orElse: () => VisitStatus.planned,
  );
}

class ItineraryActivity {
  const ItineraryActivity({
    required this.id,
    required this.attractionId,
    required this.start,
    required this.end,
    this.travelMinutes,
    this.status = VisitStatus.planned,
    this.late = false,
    this.replacement = false,
  });

  final String id;
  final String attractionId;

  /// Minutes after midnight, Sri Lanka time.
  final int start;
  final int end;

  /// Travel from the previous visit; null for the first visit of the day.
  final int? travelMinutes;
  final VisitStatus status;

  /// Ends after closing time or after the end of the day.
  final bool late;

  /// Added by a repair in place of a disrupted visit.
  final bool replacement;

  factory ItineraryActivity.fromJson(Map<String, dynamic> json) {
    return ItineraryActivity(
      id: json['id'] as String,
      attractionId: json['attractionId'] as String,
      start: (json['start'] as num).round(),
      end: (json['end'] as num).round(),
      travelMinutes: (json['travelMinutes'] as num?)?.round(),
      status: VisitStatus.parse(json['status']),
      late: json['late'] == true,
      replacement: json['replacement'] == true,
    );
  }
}

class ItineraryDay {
  const ItineraryDay({
    required this.number,
    required this.activities,
    this.date,
  });

  final int number;
  final DateTime? date;
  final List<ItineraryActivity> activities;

  factory ItineraryDay.fromJson(Map<String, dynamic> json) {
    return ItineraryDay(
      number: json['day'] as int,
      date: json['date'] is String
          ? DateTime.tryParse(json['date'] as String)
          : null,
      activities: [
        for (final activity in json['activities'] as List)
          ItineraryActivity.fromJson(activity as Map<String, dynamic>),
      ],
    );
  }
}

class Itinerary {
  const Itinerary({
    required this.version,
    required this.days,
    this.roadTimes = false,
    this.optimized = false,
    this.lunchStart = 12 * 60 + 30,
    this.lunchEnd = 13 * 60 + 30,
  });

  final int version;
  final List<ItineraryDay> days;

  /// Travel times come from the road network rather than a straight-line estimate.
  final bool roadTimes;

  /// The server assigned stops to days with its route optimiser (ROUTE-04) rather than splitting
  /// the route order evenly.
  final bool optimized;
  final int lunchStart;
  final int lunchEnd;

  bool get dated => days.isNotEmpty && days.first.date != null;

  factory Itinerary.fromJson(Map<String, dynamic> json) {
    final lunch = json['lunch'];
    return Itinerary(
      version: json['version'] as int? ?? 1,
      roadTimes: json['travel'] == 'road',
      optimized: json['optimizer'] == 'hgs',
      lunchStart: lunch is Map ? (lunch['start'] as num).round() : 12 * 60 + 30,
      lunchEnd: lunch is Map ? (lunch['end'] as num).round() : 13 * 60 + 30,
      days: [
        for (final day in json['days'] as List)
          ItineraryDay.fromJson(day as Map<String, dynamic>),
      ],
    );
  }
}

class TripDisruption {
  const TripDisruption({required this.type, required this.message});

  /// rain, closed, or behind.
  final String type;
  final String message;

  factory TripDisruption.fromJson(Map<String, dynamic> json) => TripDisruption(
    type: json['type'] as String,
    message: json['message'] as String,
  );
}

class PlanChange {
  const PlanChange({
    required this.type,
    required this.name,
    this.fromDay,
    this.toDay,
    this.fromStart,
    this.toStart,
  });

  /// moved, retimed, dropped, or added.
  final String type;
  final String name;
  final int? fromDay;
  final int? toDay;
  final int? fromStart;
  final int? toStart;

  factory PlanChange.fromJson(Map<String, dynamic> json) => PlanChange(
    type: json['type'] as String,
    name: json['name'] as String? ?? 'An attraction',
    fromDay: json['fromDay'] as int?,
    toDay: json['toDay'] as int?,
    fromStart: (json['fromStart'] as num?)?.round(),
    toStart: (json['toStart'] as num?)?.round(),
  );
}

/// A repaired plan the traveller can accept or ignore.
class TripProposal {
  const TripProposal({
    required this.id,
    required this.optimized,
    required this.changes,
    required this.itinerary,
  });

  final String id;

  /// Found by the CP-SAT solver rather than the quick greedy fallback.
  final bool optimized;
  final List<PlanChange> changes;
  final Itinerary itinerary;

  factory TripProposal.fromJson(Map<String, dynamic> json) => TripProposal(
    id: json['id'] as String,
    optimized: json['solver'] == 'cp-sat',
    changes: [
      for (final change in json['changes'] as List)
        PlanChange.fromJson(change as Map<String, dynamic>),
    ],
    itinerary: Itinerary.fromJson(json['itinerary'] as Map<String, dynamic>),
  );
}

/// The result of checking an active trip for disruptions.
class TripCheck {
  const TripCheck({required this.disruptions, this.proposal});

  final List<TripDisruption> disruptions;
  final TripProposal? proposal;

  factory TripCheck.fromJson(Map<String, dynamic> json) => TripCheck(
    disruptions: [
      for (final entry in json['disruptions'] as List? ?? const [])
        TripDisruption.fromJson(entry as Map<String, dynamic>),
    ],
    proposal: json['proposal'] is Map<String, dynamic>
        ? TripProposal.fromJson(json['proposal'] as Map<String, dynamic>)
        : null,
  );
}

/// 08:30 style label for minutes after midnight.
String clockLabel(int minutes) =>
    '${(minutes ~/ 60).toString().padLeft(2, '0')}:'
    '${(minutes % 60).toString().padLeft(2, '0')}';
