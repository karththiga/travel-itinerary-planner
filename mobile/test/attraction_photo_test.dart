import 'package:flutter_test/flutter_test.dart';
import 'package:mobile/features/attractions/data/attraction.dart';

Map<String, dynamic> _place([
  Object? photo,
  Object? descriptionSource,
  Object? coordinateSource,
]) => {
  '_id': 'a1',
  'name': 'Ceylon Tea Museum',
  'location': 'Kandy',
  'district': 'Kandy',
  'category': 'Museum',
  'latitude': 7.26,
  'longitude': 80.63,
  'photo': ?photo,
  'descriptionSource': ?descriptionSource,
  'coordinateSource': ?coordinateSource,
};

void main() {
  test('reads a served photo and its licence credit', () {
    final place = Attraction.fromJson(
      _place({
        'url': '/images/attractions/A010.jpg',
        'author': 'A. Photographer',
        'license': 'CC BY 2.0',
        'caption': 'Nearby coastline',
        'sourceUrl': 'https://commons.wikimedia.org/wiki/File:X.jpg',
      }),
    );
    expect(place.photo?.caption, 'Nearby coastline');
    expect(place.photo?.url, '/images/attractions/A010.jpg');
    expect(place.photo?.credit, 'Photo: A. Photographer · CC BY 2.0');
  });

  test('ignores missing photos and photos without credit or a local path', () {
    expect(Attraction.fromJson(_place()).photo, isNull);
    expect(
      Attraction.fromJson(_place({'url': '/images/a.jpg', 'license': 'CC0'}))
          .photo,
      isNull,
    );
    expect(
      Attraction.fromJson(
        _place({'url': 'https://x/a.jpg', 'author': 'A', 'license': 'CC0'}),
      ).photo,
      isNull,
    );
  });

  test(
    'reads a description credit and ignores one without a title or licence',
    () {
      final place = Attraction.fromJson(
        _place(null, {
          'name': 'Wikipedia',
          'title': "Baker's Falls",
          'url': 'https://en.wikipedia.org/wiki/Baker%27s_Falls',
          'license': 'CC BY-SA 4.0',
          'licenseUrl': 'https://creativecommons.org/licenses/by-sa/4.0/',
        }),
      );
      expect(
        place.descriptionSource?.credit,
        'Text: Wikipedia, "Baker\'s Falls" · CC BY-SA 4.0',
      );
      expect(Attraction.fromJson(_place()).descriptionSource, isNull);
      expect(
        Attraction.fromJson(
          _place(null, {'name': 'Wikipedia', 'license': 'CC BY-SA 4.0'}),
        ).descriptionSource,
        isNull,
      );
    },
  );

  test('reads a coordinate source with the OpenStreetMap credit wording', () {
    final place = Attraction.fromJson(
      _place(null, null, {
        'name': 'OpenStreetMap',
        'ref': 'node/1',
        'url': 'https://www.openstreetmap.org/node/1',
        'license': 'ODbL 1.0',
      }),
    );
    expect(
      place.coordinateSource?.credit,
      'Location: © OpenStreetMap contributors',
    );
    expect(Attraction.fromJson(_place()).coordinateSource, isNull);
    expect(
      Attraction.fromJson(_place(null, null, {'name': 'Wikidata'}))
          .coordinateSource,
      isNull,
    );
  });
}
