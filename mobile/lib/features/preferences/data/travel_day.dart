import '../../attractions/data/attraction.dart';
import 'itinerary.dart';

/// One planned visit with its place, from the server itinerary (ADAPT-01).
class ScheduledVisit {
  const ScheduledVisit(this.activity, this.place);

  final ItineraryActivity activity;
  final Attraction place;
}

class TravelDay {
  const TravelDay(this.number, this.stops, {this.schedule, this.date});

  final int number;
  final List<Attraction> stops;

  /// Visit times and statuses from the server; null when the app split the days itself.
  final List<ScheduledVisit>? schedule;
  final DateTime? date;

  String get title => 'Day $number · $theme';

  String get theme {
    final categories = stops
        .expand((stop) => stop.category.split('•'))
        .map((category) => category.trim())
        .where((category) => category.isNotEmpty)
        .toSet()
        .take(2);
    return categories.isEmpty ? 'Sightseeing' : categories.join(' and ');
  }

  /// Days from a server itinerary. Visits whose place is unknown are left out.
  static List<TravelDay> fromItinerary(
    Itinerary itinerary,
    List<Attraction> places,
  ) {
    final byId = {for (final place in places) place.id: place};
    return [
      for (final day in itinerary.days)
        () {
          final visits = [
            for (final activity in day.activities)
              if (byId[activity.attractionId] case final place?)
                ScheduledVisit(activity, place),
          ];
          return TravelDay(
            day.number,
            [
              for (final visit in visits)
                if (visit.activity.status != VisitStatus.skipped) visit.place,
            ],
            schedule: visits,
            date: day.date,
          );
        }(),
    ];
  }

  /// The app's own even split, used when no server itinerary is available.
  static List<TravelDay> split(List<Attraction> stops, int tripDays) {
    final planned = stops.length < tripDays ? stops.length : tripDays;
    return [
      for (var index = 0; index < planned; index++)
        TravelDay(
          index + 1,
          stops.sublist(
            (index * stops.length / planned).ceil(),
            ((index + 1) * stops.length / planned).ceil(),
          ),
        ),
    ];
  }
}
