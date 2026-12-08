import 'dart:convert';

import '../../../core/network/api_service.dart';
import '../../attractions/data/attraction.dart';

class TripPreferences {
  const TripPreferences({
    required this.interests,
    required this.tripDays,
    required this.budget,
    required this.groupType,
    required this.transport,
  });

  final List<String> interests;
  final int tripDays;
  final double budget;
  final String groupType;
  final String transport;
}

class Recommendation {
  const Recommendation(
    this.attraction,
    this.matches,
    this.discovery, {
    this.reasons = const [],
  });

  final Attraction attraction;
  final List<String> matches;
  final bool discovery;

  /// Explanations from the relevance model (REC-04); empty when tag matching ranked the list.
  final List<String> reasons;

  factory Recommendation.fromJson(Map<String, dynamic> json) {
    return Recommendation(
      Attraction.fromJson(json['attraction'] as Map<String, dynamic>),
      List<String>.from(json['matches'] as List),
      json['discovery'] == true,
      reasons: json['reasons'] is List
          ? List<String>.from(json['reasons'] as List)
          : const [],
    );
  }
}

/// What a traveller did with a suggestion: kept it in a route, bookmarked it, or removed it.
enum RecommendationAction { select, bookmark, remove }

class RoadRoute {
  const RoadRoute(
    this.coordinates,
    this.distanceKm,
    this.durationMinutes,
    this.estimate,
  );

  final List<({double longitude, double latitude})> coordinates;
  final double distanceKm;
  final double durationMinutes;
  final bool estimate;
}

class TripPlanningRepository {
  const TripPlanningRepository(this._api);

  final ApiService _api;

  Future<List<Recommendation>> recommend(
    TripPreferences preferences, {
    required List<String> excluded,
    required List<String> previous,
  }) async {
    final rows = await _request('recommendations', 'recommendations', {
      'interests': preferences.interests,
      'tripDays': preferences.tripDays,
      'budget': preferences.budget,
      'groupType': preferences.groupType,
      'transport': preferences.transport,
      'excluded': excluded,
      'previous': previous,
    });
    return rows.map(Recommendation.fromJson).toList();
  }

  /// Records implicit relevance labels for training (REC-04). Feedback is best effort: failures are
  /// ignored so they never interrupt planning.
  Future<void> sendFeedback(
    TripPreferences preferences,
    String sessionId,
    Map<String, RecommendationAction> actions,
  ) async {
    if (actions.isEmpty) return;
    try {
      await _api.planTrip('recommendations/feedback', {
        'sessionId': sessionId,
        'preferences': {
          'interests': preferences.interests,
          'tripDays': preferences.tripDays,
          'budget': preferences.budget,
          'groupType': preferences.groupType,
          'transport': preferences.transport,
        },
        'events': [
          for (final entry in actions.entries)
            {'attractionId': entry.key, 'action': entry.value.name},
        ],
      });
    } catch (_) {
      // Feedback is optional.
    }
  }

  Future<List<Attraction>> createRoute(List<String> ids) async {
    final rows = await _request('travel-route', 'stops', {
      'attractionIds': ids,
    });
    return rows.map(Attraction.fromJson).toList();
  }

  Future<RoadRoute?> roadRoute(List<String> ids, String transport) async {
    final response = await _api.planTrip('road-route', {
      'attractionIds': ids,
      'transport': transport,
    });
    if (response.statusCode != 200) {
      throw const TripPlanningException(
        'Road routing is temporarily unavailable.',
      );
    }
    final json =
        jsonDecode(utf8.decode(response.bodyBytes)) as Map<String, dynamic>;
    final route = json['route'] as Map<String, dynamic>?;
    if (route == null) return null;
    return RoadRoute(
      [
        for (final point in route['coordinates'] as List)
          (
            longitude: (point[0] as num).toDouble(),
            latitude: (point[1] as num).toDouble(),
          ),
      ],
      (route['distanceKm'] as num).toDouble(),
      (route['durationMinutes'] as num).toDouble(),
      json['estimate'] == true,
    );
  }

  Future<List<Map<String, dynamic>>> _request(
    String endpoint,
    String field,
    Map<String, Object> body,
  ) async {
    final response = await _api.planTrip(endpoint, body);
    final json = jsonDecode(utf8.decode(response.bodyBytes));
    if (response.statusCode != 200) {
      throw TripPlanningException(
        json is Map && json['message'] is String
            ? json['message'] as String
            : 'Trip planning is temporarily unavailable.',
      );
    }
    return List<Map<String, dynamic>>.from(json[field] as List);
  }
}

class TripPlanningException implements Exception {
  const TripPlanningException(this.message);

  final String message;
}
