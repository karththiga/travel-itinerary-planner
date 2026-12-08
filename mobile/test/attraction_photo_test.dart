import 'package:flutter_test/flutter_test.dart';
import 'package:mobile/features/attractions/data/attraction.dart';

Map<String, dynamic> _place([Object? photo]) => {
  '_id': 'a1',
  'name': 'Ceylon Tea Museum',
  'location': 'Kandy',
  'district': 'Kandy',
  'category': 'Museum',
  'latitude': 7.26,
  'longitude': 80.63,
  'photo': ?photo,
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
}
