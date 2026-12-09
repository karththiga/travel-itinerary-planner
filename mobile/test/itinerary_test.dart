import 'package:flutter_test/flutter_test.dart';
import 'package:mobile/features/attractions/data/attraction.dart';
import 'package:mobile/features/preferences/data/itinerary.dart';
import 'package:mobile/features/preferences/data/travel_day.dart';

Attraction _place(String id, String name) => Attraction.fromJson({
  '_id': id,
  'name': name,
  'category': 'Fort',
  'latitude': 6.0,
  'longitude': 80.2,
});

Map<String, dynamic> _visit(
  String id,
  String place,
  int start,
  String status,
) => {
  'id': id,
  'attractionId': place,
  'start': start,
  'end': start + 60,
  'travelMinutes': 15,
  'status': status,
};

void main() {
  final itinerary = Itinerary.fromJson({
    'version': 3,
    'travel': 'road',
    'optimizer': 'hgs',
    'lunch': {'start': 760, 'end': 820},
    'days': [
      {
        'day': 1,
        'date': '2026-12-09',
        'activities': [
          _visit('act-1', 'fort', 510, 'completed'),
          _visit('act-2', 'gone', 600, 'planned'),
          _visit('act-3', 'museum', 840, 'skipped'),
        ],
      },
      {'day': 2, 'date': '2026-12-10', 'activities': <Object>[]},
    ],
  });

  test('parses the server itinerary', () {
    expect(itinerary.version, 3);
    expect(itinerary.roadTimes, isTrue);
    expect(itinerary.optimized, isTrue);
    expect(
      Itinerary.fromJson({'version': 1, 'days': <Object>[]}).optimized,
      isFalse,
    );
    expect(itinerary.dated, isTrue);
    expect(itinerary.lunchStart, 760);
    final visit = itinerary.days.first.activities.first;
    expect(visit.status, VisitStatus.completed);
    expect(visit.travelMinutes, 15);
    expect(VisitStatus.parse('in-progress'), VisitStatus.inProgress);
    expect(VisitStatus.parse('unknown'), VisitStatus.planned);
    expect(clockLabel(510), '08:30');
  });

  test('days from an itinerary keep known places and hide skipped stops', () {
    final days = TravelDay.fromItinerary(itinerary, [
      _place('fort', 'Galle Fort'),
      _place('museum', 'Maritime Museum'),
    ]);
    expect(days, hasLength(2));
    expect(days.first.schedule!.map((visit) => visit.place.name), [
      'Galle Fort',
      'Maritime Museum',
    ]);
    expect(days.first.stops.map((stop) => stop.name), ['Galle Fort']);
    expect(days.last.stops, isEmpty);
    expect(days.first.date, DateTime(2026, 12, 9));
  });

  test('the app split matches the earlier behaviour', () {
    final stops = [
      for (final n in [1, 2, 3]) _place('p$n', 'Place $n'),
    ];
    expect(TravelDay.split(stops, 2).map((day) => day.stops.length), [2, 1]);
    expect(TravelDay.split(stops.take(1).toList(), 3), hasLength(1));
  });

  test('a check without disruptions has no proposal', () {
    final check = TripCheck.fromJson({
      'disruptions': <Object>[],
      'proposal': null,
    });
    expect(check.disruptions, isEmpty);
    expect(check.proposal, isNull);
    final change = PlanChange.fromJson({
      'type': 'dropped',
      'fromDay': 1,
      'fromStart': 510,
    });
    expect(change.name, 'An attraction');
  });
}
