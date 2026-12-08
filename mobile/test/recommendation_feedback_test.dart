import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:mobile/core/network/api_service.dart';
import 'package:mobile/features/preferences/data/trip_planning_repository.dart';

const _preferences = TripPreferences(
  interests: ['Nature'],
  tripDays: 2,
  budget: 30000,
  groupType: 'Solo',
  transport: 'Walking',
);

Map<String, dynamic> _recommendation([Object? reasons]) => {
  'attraction': {
    '_id': 'a1',
    'name': 'Bambarakiri Ella',
    'location': 'Matale',
    'district': 'Matale',
    'category': 'Waterfall',
    'latitude': 7.5,
    'longitude': 80.7,
  },
  'matches': ['Nature'],
  'discovery': true,
  'reasons': ?reasons,
};

void main() {
  test('reads model reasons and tolerates responses without them', () {
    expect(
      Recommendation.fromJson(
        _recommendation([
          'Matches your Nature interest',
          'Predicted relevance 82%',
        ]),
      ).reasons,
      ['Matches your Nature interest', 'Predicted relevance 82%'],
    );
    expect(Recommendation.fromJson(_recommendation()).reasons, isEmpty);
  });

  test('sends feedback events with the session and preferences', () async {
    late http.Request sent;
    final repository = TripPlanningRepository(
      ApiService(
        MockClient((request) async {
          sent = request;
          return http.Response('{"recorded":2}', 202);
        }),
      ),
    );
    await repository.sendFeedback(_preferences, 'abcdef0123456789', {
      'a1': RecommendationAction.select,
      'b2': RecommendationAction.remove,
    });
    expect(sent.url.path, '/api/recommendations/feedback');
    expect(jsonDecode(sent.body), {
      'sessionId': 'abcdef0123456789',
      'preferences': {
        'interests': ['Nature'],
        'tripDays': 2,
        'budget': 30000.0,
        'groupType': 'Solo',
        'transport': 'Walking',
      },
      'events': [
        {'attractionId': 'a1', 'action': 'select'},
        {'attractionId': 'b2', 'action': 'remove'},
      ],
    });
  });

  test('feedback failures never reach the planner', () async {
    final repository = TripPlanningRepository(
      ApiService(
        MockClient((_) async => throw http.ClientException('offline')),
      ),
    );
    await repository.sendFeedback(_preferences, 'abcdef0123456789', {
      'a1': RecommendationAction.bookmark,
    });
  });
}
