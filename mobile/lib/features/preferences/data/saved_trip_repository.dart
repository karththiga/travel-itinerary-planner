import '../../attractions/data/attraction.dart';
import '../../auth/data/auth_repository.dart';
import 'trip_planning_repository.dart';

class SavedTrip {
  const SavedTrip({
    required this.id,
    required this.preferences,
    required this.stops,
    this.itinerary,
  });

  final String id;
  final TripPreferences preferences;

  /// Every place in the trip, including replacements added by a repair.
  final List<Attraction> stops;

  /// Server-side plan (ADAPT-01); null for trips saved before it existed.
  final Itinerary? itinerary;

  factory SavedTrip.fromJson(Map<String, dynamic> json) {
    return SavedTrip(
      id: json['id'] as String,
      preferences: TripPreferences.fromJson(
        json['preferences'] as Map<String, dynamic>,
      ),
      stops: (json['stops'] as List)
          .map((stop) => Attraction.fromJson(stop as Map<String, dynamic>))
          .toList(),
      itinerary: json['itinerary'] is Map<String, dynamic>
          ? Itinerary.fromJson(json['itinerary'] as Map<String, dynamic>)
          : null,
    );
  }
}

class SavedTripRepository {
  const SavedTripRepository(this._auth);

  final AuthRepository _auth;

  Future<List<SavedTrip>> load() async {
    final payload = await _auth.accountRequest('GET', '/trips');
    return (payload['trips'] as List)
        .map((trip) => SavedTrip.fromJson(trip as Map<String, dynamic>))
        .toList();
  }

  Future<void> save(TripPreferences preferences, List<Attraction> stops) async {
    await _auth.accountRequest(
      'POST',
      '/trips',
      body: {
        'preferences': preferences.toJson(),
        'attractionIds': stops.map((stop) => stop.id).toList(),
      },
    );
  }

  Future<void> remove(String id) async =>
      _auth.accountRequest('DELETE', '/trips/$id');

  /// Sets the first day of a saved trip so it can be followed (ADAPT-01).
  Future<SavedTrip> setStartDate(String id, DateTime date) async => _trip(
    await _auth.accountRequest(
      'PATCH',
      '/trips/$id',
      body: {'startDate': isoDate(date)},
    ),
  );

  Future<SavedTrip> setStatus(
    String id,
    String activityId,
    VisitStatus status,
  ) async => _trip(
    await _auth.accountRequest(
      'PATCH',
      '/trips/$id/activities/$activityId',
      body: {'status': status.value},
    ),
  );

  /// Looks for rain, closures, and delays, and returns a repaired plan if one is needed.
  Future<(SavedTrip, TripCheck)> check(String id) async {
    final result = await _auth.accountRequest(
      'POST',
      '/trips/$id/check',
      body: {},
    );
    return (_trip(result), TripCheck.fromJson(result));
  }

  Future<SavedTrip> accept(String id, String proposalId) async => _trip(
    await _auth.accountRequest(
      'POST',
      '/trips/$id/proposals/$proposalId/accept',
      body: {},
    ),
  );

  SavedTrip _trip(Map<String, dynamic> result) {
    final trip = result['trip'];
    if (trip is! Map<String, dynamic>) {
      throw const AuthException('The server returned an invalid trip.');
    }
    return SavedTrip.fromJson(trip);
  }
}
