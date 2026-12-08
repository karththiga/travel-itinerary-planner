import 'dart:convert';

import 'admission.dart';

/// A photo served by the API, with the credit its licence requires.
class AttractionPhotoInfo {
  const AttractionPhotoInfo({
    required this.url,
    required this.author,
    required this.license,
    this.licenseUrl,
    this.sourceUrl,
    this.caption,
  });

  final String url;
  final String author;
  final String license;
  final String? licenseUrl;
  final String? sourceUrl;
  final String? caption;

  String get credit => 'Photo: $author · $license';

  static AttractionPhotoInfo? fromJson(Object? json) {
    if (json is! Map) return null;
    final url = json['url'];
    final author = json['author'];
    final license = json['license'];
    if (url is! String ||
        !url.startsWith('/images/') ||
        author is! String ||
        license is! String) {
      return null;
    }
    return AttractionPhotoInfo(
      url: url,
      author: author,
      license: license,
      licenseUrl: json['licenseUrl'] as String?,
      sourceUrl: json['sourceUrl'] as String?,
      caption: json['caption'] is String ? json['caption'] as String : null,
    );
  }
}

/// Where a description came from (Wikipedia) and the credit its licence requires.
class DescriptionSourceInfo {
  const DescriptionSourceInfo({
    required this.name,
    required this.title,
    required this.license,
    this.url,
    this.licenseUrl,
  });

  final String name;
  final String title;
  final String license;
  final String? url;
  final String? licenseUrl;

  String get credit => 'Text: $name, "$title" · $license';

  static DescriptionSourceInfo? fromJson(Object? json) {
    if (json is! Map) return null;
    final name = json['name'];
    final title = json['title'];
    final license = json['license'];
    if (name is! String || title is! String || license is! String) return null;
    return DescriptionSourceInfo(
      name: name,
      title: title,
      license: license,
      url: json['url'] is String ? json['url'] as String : null,
      licenseUrl: json['licenseUrl'] is String
          ? json['licenseUrl'] as String
          : null,
    );
  }
}

/// Where looked-up coordinates came from (OpenStreetMap or Wikidata).
class CoordinateSourceInfo {
  const CoordinateSourceInfo({
    required this.name,
    required this.license,
    this.url,
    this.licenseUrl,
  });

  final String name;
  final String license;
  final String? url;
  final String? licenseUrl;

  /// OpenStreetMap's licence asks for this exact wording.
  String get credit => name == 'OpenStreetMap'
      ? 'Location: © OpenStreetMap contributors'
      : 'Location: $name';

  static CoordinateSourceInfo? fromJson(Object? json) {
    if (json is! Map) return null;
    final name = json['name'];
    final license = json['license'];
    if (name is! String || license is! String) return null;
    return CoordinateSourceInfo(
      name: name,
      license: license,
      url: json['url'] is String ? json['url'] as String : null,
      licenseUrl: json['licenseUrl'] is String
          ? json['licenseUrl'] as String
          : null,
    );
  }
}

class Attraction {
  final String id;
  final String name;
  final List<String> aliases;
  final String location;
  final String district;
  final String category;
  final String description;
  final DescriptionSourceInfo? descriptionSource;
  final double latitude;
  final double longitude;
  final CoordinateSourceInfo? coordinateSource;
  final String openingTime;
  final String closingTime;
  final int estimatedVisitDuration;
  final double entryFee;
  final bool? freeAdmission;
  final String environment;
  final double popularityScore;
  final AttractionPhotoInfo? photo;

  Attraction({
    required this.id,
    required this.name,
    this.aliases = const [],
    required this.location,
    required this.district,
    required this.category,
    required this.description,
    this.descriptionSource,
    required this.latitude,
    required this.longitude,
    this.coordinateSource,
    required this.openingTime,
    required this.closingTime,
    required this.estimatedVisitDuration,
    required this.entryFee,
    this.freeAdmission,
    required this.environment,
    required this.popularityScore,
    this.photo,
  });

  String get bookmarkKey => id.isEmpty
      ? 'place:${jsonEncode([name, location, district])}'
      : 'attraction:$id';

  String get admissionLabel {
    if (entryFee.isFinite && entryFee > 0) {
      return 'LKR ${entryFee.toStringAsFixed(2)}';
    }
    if (freeAdmission == true) return 'Free';
    if (freeAdmission == false) return admissionNotListed;
    return curatedAdmission([name, ...aliases]) ?? admissionNotListed;
  }

  String get displayLocation => [
    location.trim(),
    district.trim(),
  ].where((part) => part.isNotEmpty).toSet().join(', ');

  String? get visitDuration {
    if (estimatedVisitDuration <= 0) return null;
    final hours = estimatedVisitDuration ~/ 60;
    final minutes = estimatedVisitDuration % 60;
    return [
      if (hours > 0) '$hours ${hours == 1 ? 'hr' : 'hrs'}',
      if (minutes > 0) '$minutes min',
    ].join(' ');
  }

  factory Attraction.fromJson(Map<String, dynamic> json) {
    return Attraction(
      id: json['_id'] ?? '',
      name: json['name'] ?? '',
      aliases:
          (json['aliases'] as List?)?.whereType<String>().toList() ?? const [],
      location: json['location'] ?? '',
      district: json['district'] ?? '',
      category: json['category'] ?? '',
      description: json['description'] ?? '',
      descriptionSource: DescriptionSourceInfo.fromJson(
        json['descriptionSource'],
      ),
      latitude: (json['latitude'] ?? 0).toDouble(),
      longitude: (json['longitude'] ?? 0).toDouble(),
      coordinateSource: CoordinateSourceInfo.fromJson(json['coordinateSource']),
      openingTime: json['openingTime'] ?? '',
      closingTime: json['closingTime'] ?? '',
      estimatedVisitDuration:
          (json['estimatedVisitDuration'] as num?)?.round() ?? 0,
      entryFee: (json['entryFee'] as num?)?.toDouble() ?? 0,
      freeAdmission: json['freeAdmission'] as bool?,
      environment: json['environment'] ?? '',
      popularityScore: (json['popularityScore'] ?? 0).toDouble(),
      photo: AttractionPhotoInfo.fromJson(json['photo']),
    );
  }
}
