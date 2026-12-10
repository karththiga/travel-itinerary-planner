import 'dart:async';
import 'dart:convert';

import '../../../core/network/api_service.dart';
import '../../preferences/data/trip_planning_repository.dart';
import 'assistant_message.dart';

export 'assistant_message.dart';

/// The travel assistant (ASSIST-01): questions answered from the ExploreLanka guide, and
/// explanations of why a place was suggested.
class AssistantRepository {
  const AssistantRepository(this._api);

  final ApiService _api;

  /// The earlier messages sent with a question, so follow-ups such as "and on day 2?" make sense.
  static const historyLimit = 6;

  Future<AssistantMessage> ask(
    String question, {
    List<AssistantMessage> history = const [],
    AssistantTrip? trip,
  }) async {
    final earlier = history.where((message) => !message.failed).toList();
    final json = await _post('chat', {
      'question': question,
      'history': [
        for (final message in earlier.skip(
          earlier.length > historyLimit ? earlier.length - historyLimit : 0,
        ))
          {
            'role': message.fromUser ? 'user' : 'assistant',
            'content': message.text,
          },
      ],
      if (trip != null) 'trip': trip.toJson(),
    }, 'The travel assistant is unavailable right now.');
    return AssistantMessage.fromJson(json);
  }

  Future<Explanation> explain({
    required String attractionId,
    required String name,
    required TripPreferences preferences,
    List<String> reasons = const [],
    List<String> notes = const [],
    bool discovery = false,
  }) async {
    final json = await _post('explain', {
      'attractionId': attractionId,
      'name': name,
      'preferences': preferences.toJson(),
      'reasons': reasons,
      'notes': notes,
      'discovery': discovery,
    }, 'Could not explain this suggestion. Please try again.');
    return Explanation.fromJson(json);
  }

  Future<Map<String, dynamic>> _post(
    String action,
    Map<String, Object?> body,
    String fallback,
  ) async {
    try {
      final response = await _api.askAssistant(action, body);
      final json = jsonDecode(utf8.decode(response.bodyBytes));
      if (response.statusCode != 200 || json is! Map<String, dynamic>) {
        throw AssistantException(
          json is Map && json['message'] is String
              ? json['message'] as String
              : fallback,
        );
      }
      return json;
    } on AssistantException {
      rethrow;
    } on TimeoutException {
      throw const AssistantException(
        'The assistant took too long to answer. Please try again.',
      );
    } catch (_) {
      throw AssistantException(fallback);
    }
  }
}

class AssistantException implements Exception {
  const AssistantException(this.message);

  final String message;
}
