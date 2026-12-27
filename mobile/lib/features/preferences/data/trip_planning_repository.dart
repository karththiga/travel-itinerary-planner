import 'dart:convert';

import '../../../core/network/api_service.dart';
import '../../attractions/data/attraction.dart';
import 'itinerary.dart';

export 'itinerary.dart';

class TripPreferences {
  const TripPreferences({
    required this.interests,
    required this.tripDays,
    required this.budget,
    required this.groupType,
    required this.transport,
    this.startDate,
    this.groupSize,
  });

  final List<String> interests;
  final int tripDays;
  final double budget;
  final String groupType;
  final String transport;

  /// First day of the trip (CTX-01). Optional: with it, the planner checks the weather forecast
  /// and the season for those dates.
  final DateTime? startDate;

  /// Number of travellers (CTX-01). Optional: the server assumes a size from [groupType].
  final int? groupSize;

  factory TripPreferences.fromJson(Map<String, dynamic> json) {
    return TripPreferences(
      interests: List<String>.from(json['interests'] as List),
      tripDays: json['tripDays'] as int,
      budget: (json['budget'] as num).toDouble(),
      groupType: json['groupType'] as String,
      transport: json['transport'] as String,
      startDate: json['startDate'] is String
          ? DateTime.tryParse(json['startDate'] as String)
          : null,
      groupSize: json['groupSize'] is int ? json['groupSize'] as int : null,
    );
  }

  Map<String, Object> toJson() => {
    'interests': interests,
    'tripDays': tripDays,
    'budget': budget,
    'groupType': groupType,
    'transport': transport,
    if (startDate case final date?) 'startDate': isoDate(date),
    'groupSize': ?groupSize,
  };
}

/// A calendar date as YYYY-MM-DD, without time or time zone.
String isoDate(DateTime date) =>
    '${date.year.toString().padLeft(4, '0')}-'
    '${date.month.toString().padLeft(2, '0')}-'
    '${date.day.toString().padLeft(2, '0')}';

class Recommendation {
  const Recommendation(
    this.attraction,
    this.matches,
    this.discovery, {
    this.reasons = const [],
    this.context,
  });

  final Attraction attraction;
  final List<String> matches;
  final bool discovery;

  /// Explanations from the relevance model (REC-04); empty when tag matching ranked the list.
  final List<String> reasons;

  /// Trip-date suitability (CTX-01); null when the intelligence service did not rank the list.
  final RecommendationContext? context;

  factory Recommendation.fromJson(Map<String, dynamic> json) {
    return Recommendation(
      Attraction.fromJson(json['attraction'] as Map<String, dynamic>),
      List<String>.from(json['matches'] as List),
      json['discovery'] == true,
      reasons: json['reasons'] is List
          ? List<String>.from(json['reasons'] as List)
          : const [],
      context: json['context'] is Map<String, dynamic>
          ? RecommendationContext.fromJson(
              json['context'] as Map<String, dynamic>,
            )
          : null,
    );
  }
}

/// Rule, weather and uncertainty notes for one suggestion (CTX-01).
class RecommendationContext {
  const RecommendationContext({
    this.reasons = const [],
    this.uncertain = false,
    this.weather,
  });

  /// Notes from the context rules, such as likely rain or the best months to visit.
  final List<String> reasons;

  /// The conformal prediction set holds both outcomes: the model cannot tell if this suits.
  final bool uncertain;
  final TripWeather? weather;

  factory RecommendationContext.fromJson(Map<String, dynamic> json) {
    return RecommendationContext(
      reasons: json['reasons'] is List
          ? List<String>.from(json['reasons'] as List)
          : const [],
      uncertain: json['uncertain'] == true,
      weather: json['weather'] is Map<String, dynamic>
          ? TripWeather.fromJson(json['weather'] as Map<String, dynamic>)
          : null,
    );
  }
}

/// Forecast over the trip dates for the attraction's district (Open-Meteo).
class TripWeather {
  const TripWeather({required this.maxRainProbability, this.temperatureMax});

  final int maxRainProbability;
  final double? temperatureMax;

  factory TripWeather.fromJson(Map<String, dynamic> json) {
    return TripWeather(
      maxRainProbability: (json['maxRainProbability'] as num? ?? 0).round(),
      temperatureMax: (json['temperatureMax'] as num?)?.toDouble(),
    );
  }
}

/// What a traveller did with a suggestion: kept it in a route, bookmarked it, or removed it.
/// Feedback on a suggestion (REC-04). [select], [bookmark] and [remove] are implicit;
/// [like] and [dislike] are the explicit thumbs on each card.
/// Feedback on a suggestion. [dislike] means "Not interested"; [visited] and
/// [similar] are the other thumbs-down reasons, which the server keeps out of
/// relevance labels.
enum RecommendationAction {
  select,
  bookmark,
  remove,
  like,
  dislike,
  visited,
  similar,
}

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
  const TripPlanningRepository(this._api, {this._sessionToken});

  final ApiService _api;

  /// Reads the signed-in session token, so feedback from one person's trips can be grouped
  /// under an anonymous participant id on the server.
  final String? Function()? _sessionToken;

  Future<List<Recommendation>> recommend(
    TripPreferences preferences, {
    required List<String> excluded,
    required List<String> previous,
    List<String> anchors = const [],
  }) async {
    final rows = await _request('recommendations', 'recommendations', {
      ...preferences.toJson(),
      'excluded': excluded,
      'previous': previous,
      // Places the trip is built around, for the relevance model's location features (REC-04).
      if (anchors.isNotEmpty) 'anchors': anchors,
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
        'preferences': preferences.toJson(),
        'events': [
          for (final entry in actions.entries)
            {'attractionId': entry.key, 'action': entry.value.name},
        ],
      }, token: _sessionToken?.call());
    } catch (_) {
      // Feedback is optional.
    }
  }

  /// Day plan with visit times from the server (ADAPT-01), or null when it is unavailable so the
  /// app can fall back to its own day split.
  Future<Itinerary?> itinerary(
    TripPreferences preferences,
    List<String> ids,
  ) async {
    try {
      final response = await _api.planTrip('itineraries', {
        'preferences': preferences.toJson(),
        'attractionIds': ids,
      });
      if (response.statusCode != 200) return null;
      final json = jsonDecode(utf8.decode(response.bodyBytes));
      return Itinerary.fromJson(json['itinerary'] as Map<String, dynamic>);
    } catch (_) {
      return null;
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
