import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:mobile/core/network/api_service.dart';
import 'package:mobile/features/assistant/data/assistant_repository.dart';
import 'package:mobile/features/assistant/presentation/assistant_screen.dart';
import 'package:mobile/features/assistant/presentation/explanation_sheet.dart';
import 'package:mobile/features/preferences/data/trip_planning_repository.dart';

const _preferences = TripPreferences(
  interests: ['Wildlife'],
  tripDays: 2,
  budget: 30000,
  groupType: 'Solo',
  transport: 'Car',
);

http.Response _json(Object body, [int status = 200]) => http.Response(
  jsonEncode(body),
  status,
  headers: {'content-type': 'application/json; charset=utf-8'},
);

const _answer = {
  'answer': 'Yala has the most leopards [S1]. Safaris cost LKR 12,000 [S1].',
  'mode': 'llm',
  'sources': [
    {
      'tag': 'S1',
      'kind': 'attraction',
      'id': 'y1',
      'name': 'Yala National Park',
    },
  ],
  'unverified': ['LKR 12,000'],
  'model': 'llama3.2:3b',
};

void main() {
  test('asks with recent history and the trip, and reads the answer', () async {
    late Map<String, dynamic> sent;
    final repository = AssistantRepository(
      ApiService(
        MockClient((request) async {
          expect(request.url.path, '/api/assistant/chat');
          sent = jsonDecode(request.body) as Map<String, dynamic>;
          return _json(_answer);
        }),
      ),
    );
    final history = [
      for (var i = 0; i < 4; i++) ...[
        AssistantMessage.user('question $i'),
        AssistantMessage(text: 'answer $i', fromUser: false),
      ],
      const AssistantMessage.error('Offline'),
    ];
    final reply = await repository.ask(
      'Where are leopards?',
      history: history,
      trip: const AssistantTrip(
        preferences: _preferences,
        days: [
          ['y1'],
          [],
        ],
      ),
    );
    expect(sent['question'], 'Where are leopards?');
    expect((sent['history'] as List).length, AssistantRepository.historyLimit);
    expect((sent['history'] as List).first, {
      'role': 'user',
      'content': 'question 1',
    });
    expect((sent['history'] as List).last, {
      'role': 'assistant',
      'content': 'answer 3',
    });
    expect(sent['trip'], {
      'preferences': _preferences.toJson(),
      'days': [
        ['y1'],
        [],
      ],
    });
    expect(reply.generated, isTrue);
    expect(
      reply.displayText,
      'Yala has the most leopards. Safaris cost LKR 12,000.',
    );
    expect(reply.sources.single.name, 'Yala National Park');
    expect(reply.unverified, ['LKR 12,000']);
  });

  test('reports server messages and explains suggestions', () async {
    final repository = AssistantRepository(
      ApiService(
        MockClient((request) async {
          if (request.url.path.endsWith('/chat')) {
            return _json({
              'message': 'The travel assistant is unavailable right now.',
            }, 503);
          }
          final body = jsonDecode(request.body) as Map<String, dynamic>;
          expect(body['attractionId'], 'y1');
          expect(body['reasons'], ['Matches your Wildlife interest']);
          expect(body['discovery'], isTrue);
          return _json({
            'explanation': 'Yala was suggested because…',
            'mode': 'template',
          });
        }),
      ),
    );
    await expectLater(
      repository.ask('Hi'),
      throwsA(
        isA<AssistantException>().having(
          (error) => error.message,
          'message',
          'The travel assistant is unavailable right now.',
        ),
      ),
    );
    final explanation = await repository.explain(
      attractionId: 'y1',
      name: 'Yala',
      preferences: _preferences,
      reasons: ['Matches your Wildlife interest'],
      discovery: true,
    );
    expect(explanation.text, 'Yala was suggested because…');
    expect(explanation.generated, isFalse);
  });

  testWidgets('the chat shows the answer, its sources and what to check', (
    tester,
  ) async {
    final repository = AssistantRepository(
      ApiService(MockClient((request) async => _json(_answer))),
    );
    await tester.pumpWidget(
      MaterialApp(home: AssistantScreen(repository: repository)),
    );
    expect(find.text('Sri Lanka guide'), findsOneWidget);
    await tester.tap(find.text('Where can I see leopards?'));
    await tester.pumpAndSettle();
    expect(
      find.text('Yala has the most leopards. Safaris cost LKR 12,000.'),
      findsOneWidget,
    );
    expect(find.text('Sources: Yala National Park'), findsOneWidget);
    expect(
      find.text('Not in the guide, check before you go: LKR 12,000'),
      findsOneWidget,
    );
    expect(find.text('Offline answer from the guide'), findsNothing);
  });

  testWidgets('an offline answer and an error are labelled', (tester) async {
    var calls = 0;
    final repository = AssistantRepository(
      ApiService(
        MockClient((request) async {
          calls++;
          return calls == 1
              ? _json({
                  'answer': 'The model is offline. • Yala [S1]',
                  'mode': 'retrieval',
                  'sources': [],
                  'unverified': [],
                })
              : _json({'message': 'Too many requests.'}, 429);
        }),
      ),
    );
    await tester.pumpWidget(
      MaterialApp(
        home: AssistantScreen(
          repository: repository,
          trip: const AssistantTrip(preferences: _preferences, days: []),
        ),
      ),
    );
    expect(find.text('About your trip'), findsOneWidget);
    await tester.enterText(find.byType(TextField), 'What is on day 1?');
    await tester.tap(find.byTooltip('Send'));
    await tester.pumpAndSettle();
    expect(find.text('Offline answer from the guide'), findsOneWidget);
    await tester.enterText(find.byType(TextField), 'And day 2?');
    await tester.tap(find.byTooltip('Send'));
    await tester.pumpAndSettle();
    expect(find.text('Too many requests.'), findsOneWidget);
  });

  testWidgets('the explanation sheet loads and labels the explanation', (
    tester,
  ) async {
    await tester.pumpWidget(
      MaterialApp(
        home: Builder(
          builder: (context) => TextButton(
            onPressed: () => showExplanationSheet(
              context,
              name: 'Yala',
              load: () async => const Explanation(
                'You like wildlife, and Yala has leopards.',
                generated: true,
              ),
            ),
            child: const Text('Why this?'),
          ),
        ),
      ),
    );
    await tester.tap(find.text('Why this?'));
    await tester.pumpAndSettle();
    expect(find.text('Why Yala?'), findsOneWidget);
    expect(
      find.text('You like wildlife, and Yala has leopards.'),
      findsOneWidget,
    );
    expect(
      find.text('Written by AI from the reasons this place was suggested.'),
      findsOneWidget,
    );
  });
}
