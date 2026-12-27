import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:mobile/core/network/api_service.dart';
import 'package:mobile/features/preferences/data/trip_planning_repository.dart';
import 'package:mobile/features/preferences/presentation/recommendations_screen.dart';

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

  test('reads trip-date context and tolerates its absence', () {
    final item = Recommendation.fromJson({
      ..._recommendation(),
      'context': {
        'excluded': false,
        'reasons': ['Best visited in Jan, Feb'],
        'uncertain': true,
        'weather': {'maxRainProbability': 72.4, 'temperatureMax': 30},
      },
    });
    expect(item.context!.reasons, ['Best visited in Jan, Feb']);
    expect(item.context!.uncertain, isTrue);
    expect(item.context!.weather!.maxRainProbability, 72);
    expect(item.context!.weather!.temperatureMax, 30.0);
    expect(Recommendation.fromJson(_recommendation()).context, isNull);
  });

  test('sends the start date and group size only when chosen', () {
    final dated = TripPreferences(
      interests: const ['Nature'],
      tripDays: 2,
      budget: 30000,
      groupType: 'Family',
      transport: 'Car',
      startDate: DateTime(2027, 1, 5),
      groupSize: 5,
    );
    expect(dated.toJson()['startDate'], '2027-01-05');
    expect(dated.toJson()['groupSize'], 5);
    final roundTrip = TripPreferences.fromJson(
      jsonDecode(jsonEncode(dated.toJson())) as Map<String, dynamic>,
    );
    expect(roundTrip.startDate, DateTime(2027, 1, 5));
    expect(roundTrip.groupSize, 5);
    expect(_preferences.toJson().keys, isNot(contains('startDate')));
    expect(_preferences.toJson().keys, isNot(contains('groupSize')));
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

  test(
    'feedback sends the session token when signed in, and ratings',
    () async {
      final sent = <http.Request>[];
      String? token = 'signed-in-token';
      final repository = TripPlanningRepository(
        ApiService(
          MockClient((request) async {
            sent.add(request);
            return http.Response('{"recorded":1}', 202);
          }),
        ),
        sessionToken: () => token,
      );
      await repository.sendFeedback(_preferences, 'abcdef0123456789', {
        'a1': RecommendationAction.like,
      });
      token = null;
      await repository.sendFeedback(_preferences, 'abcdef0123456789', {
        'b2': RecommendationAction.dislike,
      });
      expect(sent[0].headers['authorization'], 'Bearer signed-in-token');
      expect(sent[1].headers.containsKey('authorization'), isFalse);
      expect(
        [
          for (final request in sent)
            jsonDecode(request.body)['events'][0]['action'],
        ],
        ['like', 'dislike'],
      );
    },
  );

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

  testWidgets('sends liked, bookmarked and saved-trip places as anchors', (
    tester,
  ) async {
    final anchors = <Object?>[];
    final repository = TripPlanningRepository(
      ApiService(
        MockClient((request) async {
          if (request.url.path.endsWith('/feedback')) {
            return http.Response('{"recorded":1}', 202);
          }
          anchors.add(jsonDecode(request.body)['anchors']);
          return http.Response(
            jsonEncode({
              'recommendations': [_recommendation()],
            }),
            200,
          );
        }),
      ),
    );
    await tester.pumpWidget(
      MaterialApp(
        home: RecommendationsScreen(
          preferences: _preferences,
          repository: repository,
          bookmarks: ValueNotifier({'attraction:b1', 'featured:Ella'}),
          onToggleSaved: (_) {},
          onOpen: (_) {},
          onSaveTrip: (_, _) async {},
          loadTripStops: () async => ['s1', 'b1'],
        ),
      ),
    );
    await tester.pumpAndSettle();
    // Bookmarked attractions come before trip stops; featured bookmarks and repeats are skipped.
    expect(anchors.single, ['b1', 's1']);
    await tester.ensureVisible(find.byTooltip('Good suggestion'));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Good suggestion'));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.text('Regenerate suggestions'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Regenerate suggestions'));
    await tester.pumpAndSettle();
    expect(anchors.last, ['a1', 'b1', 's1']);
  });

  test('omits anchors when there are none', () async {
    late http.Request sent;
    final repository = TripPlanningRepository(
      ApiService(
        MockClient((request) async {
          sent = request;
          return http.Response('{"recommendations":[]}', 200);
        }),
      ),
    );
    await repository.recommend(_preferences, excluded: [], previous: []);
    expect(jsonDecode(sent.body), isNot(contains('anchors')));
  });
}
