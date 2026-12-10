import '../../preferences/data/trip_planning_repository.dart';

/// Where a fact in an answer came from: an attraction's guide entry, the trip, or the forecast.
class AssistantSource {
  const AssistantSource({
    required this.tag,
    required this.kind,
    required this.name,
    this.id,
  });

  final String tag;
  final String kind;
  final String name;
  final String? id;

  factory AssistantSource.fromJson(Map<String, dynamic> json) {
    return AssistantSource(
      tag: json['tag'] as String? ?? '',
      kind: json['kind'] as String? ?? 'attraction',
      name: json['name'] as String? ?? '',
      id: json['id'] as String?,
    );
  }
}

class AssistantMessage {
  const AssistantMessage({
    required this.text,
    required this.fromUser,
    this.sources = const [],
    this.unverified = const [],
    this.generated = true,
    this.failed = false,
  });

  const AssistantMessage.user(this.text)
    : fromUser = true,
      sources = const [],
      unverified = const [],
      generated = false,
      failed = false;

  const AssistantMessage.error(this.text)
    : fromUser = false,
      sources = const [],
      unverified = const [],
      generated = false,
      failed = true;

  final String text;
  final bool fromUser;
  final List<AssistantSource> sources;

  /// Times or prices in the answer that the guide does not contain; the traveller should check them.
  final List<String> unverified;

  /// True when the language model wrote the answer; false when the guide entries were listed
  /// because the model was offline.
  final bool generated;

  /// An error shown in the conversation; it is not sent back as history.
  final bool failed;

  /// The answer without its source tags such as [S1], which the sources list shows instead.
  String get displayText => text
      .replaceAll(RegExp(r'\s?\[(S\d+|T|W)\]'), '')
      .replaceAll(RegExp(r'[ \t]+([.,;])'), r'$1')
      .trim();

  factory AssistantMessage.fromJson(Map<String, dynamic> json) {
    return AssistantMessage(
      text: json['answer'] as String? ?? '',
      fromUser: false,
      sources: [
        for (final source in json['sources'] as List? ?? const [])
          AssistantSource.fromJson(source as Map<String, dynamic>),
      ],
      unverified: List<String>.from(json['unverified'] as List? ?? const []),
      generated: json['mode'] == 'llm',
    );
  }
}

/// A trip the traveller is asking about: its preferences and attraction ids per day.
class AssistantTrip {
  const AssistantTrip({required this.preferences, required this.days});

  final TripPreferences preferences;
  final List<List<String>> days;

  Map<String, Object> toJson() => {
    'preferences': preferences.toJson(),
    'days': days,
  };
}

/// Why a place was suggested, in plain sentences.
class Explanation {
  const Explanation(this.text, {required this.generated});

  final String text;

  /// True when the language model wrote it; false when it was built from the reasons.
  final bool generated;

  factory Explanation.fromJson(Map<String, dynamic> json) {
    return Explanation(
      json['explanation'] as String? ?? '',
      generated: json['mode'] == 'llm',
    );
  }
}
