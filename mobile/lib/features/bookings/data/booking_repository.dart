import '../../auth/data/auth_repository.dart';

class BookingSelection {
  const BookingSelection(this.attractionIds, {this.tripDays});

  final List<String> attractionIds;
  final int? tripDays;
  bool get isItinerary => tripDays != null;

  Map<String, dynamic> toJson() => {
    'type': isItinerary ? 'itinerary' : 'attraction',
    'attractionIds': attractionIds,
    if (isItinerary) 'tripDays': tripDays,
  };
}

class BookingHotel {
  BookingHotel.fromJson(Map<String, dynamic> json)
    : id = json['_id'] as String,
      name = json['name'] as String,
      district = json['district'] as String,
      nightlyRateMinor = json['nightlyRateMinor'] as int?,
      sample = json['sample'] == true;

  final String id;
  final String name;
  final String district;
  final int? nightlyRateMinor;
  final bool sample;
}

enum BookingCard {
  visa('VISA', 'Visa'),
  mastercard('MASTER', 'Mastercard');

  const BookingCard(this.code, this.label);

  final String code;
  final String label;
}

class LodgingCharge {
  LodgingCharge.fromJson(Map<String, dynamic> json)
    : nightlyRateMinor = json['nightlyRateMinor'] as int,
      nights = json['nights'] as int,
      subtotal = json['subtotal'] as int,
      sample = json['sample'] == true;

  final int nightlyRateMinor;
  final int nights;
  final int subtotal;
  final bool sample;
}

String formatBookingAmount(int amount, {String currency = 'LKR'}) =>
    '$currency ${amount ~/ 100}.${(amount % 100).toString().padLeft(2, '0')}';

class BookingPricing {
  BookingPricing.fromJson(Map<String, dynamic> json)
    : demo = json['demo'] == true,
      currency = json['currency'] as String,
      platformFee = json['platformFee'] as int,
      total = json['total'] as int,
      lodging = json['lodging'] is Map<String, dynamic>
          ? LodgingCharge.fromJson(json['lodging'] as Map<String, dynamic>)
          : null,
      admission = (json['admission'] as List)
          .map(
            (line) => (
              name: line['name'] as String,
              subtotal: line['subtotal'] as int?,
            ),
          )
          .toList();

  final bool demo;
  final String currency;
  final int platformFee;
  final int total;
  final LodgingCharge? lodging;
  final List<({String name, int? subtotal})> admission;

  String format(int amount) => formatBookingAmount(amount, currency: currency);
}

class Booking {
  Booking.fromJson(Map<String, dynamic> json)
    : id = json['_id'] as String,
      title = json['attractionName'] as String,
      visitDate = json['visitDate'] as String,
      status = json['status'] as String,
      partySize = json['partySize'] as int,
      paymentState = json['payment']?['state'] as String?,
      pricing = json['pricing'] is Map<String, dynamic>
          ? BookingPricing.fromJson(json['pricing'] as Map<String, dynamic>)
          : null,
      hotelName = json['hotel']?['name'] as String?,
      checkoutDate = json['hotel']?['checkoutDate'] as String?,
      tripDays = json['itinerary']?['tripDays'] as int?,
      dayStops = _readDayStops(json['itinerary']?['stops'] as List?);

  static Map<int, List<String>> _readDayStops(List? stops) {
    final days = <int, List<String>>{};
    for (final stop in stops ?? []) {
      final day = stop['day'] as int;
      (days[day] ??= []).add(stop['name'] as String);
    }
    return days;
  }

  final String id;
  final String title;
  final String visitDate;
  final String status;
  final int partySize;
  final String? paymentState;
  final BookingPricing? pricing;
  final String? hotelName;
  final String? checkoutDate;
  final int? tripDays;
  final Map<int, List<String>> dayStops;
}

class BookingRepository {
  const BookingRepository(this._auth);

  final AuthRepository _auth;

  Future<List<BookingHotel>> hotels(BookingSelection selection) async {
    final response = await _auth.accountRequest(
      'POST',
      '/booking-hotels',
      body: selection.toJson(),
    );
    return (response['hotels'] as List)
        .map((hotel) => BookingHotel.fromJson(hotel as Map<String, dynamic>))
        .toList();
  }

  Future<List<Booking>> list() async {
    final response = await _auth.accountRequest('GET', '/bookings');
    return (response['bookings'] as List)
        .map((booking) => Booking.fromJson(booking as Map<String, dynamic>))
        .toList();
  }

  Future<Booking> review(String id) async {
    final response = await _auth.accountRequest('POST', '/bookings/$id/review');
    return Booking.fromJson(response['booking'] as Map<String, dynamic>);
  }

  Future<Booking> completeDemo(String id, BookingCard card) async {
    final response = await _auth.accountRequest(
      'POST',
      '/bookings/$id/demo-payment',
      body: {'method': card.code},
    );
    return Booking.fromJson(response['booking'] as Map<String, dynamic>);
  }

  Future<Uri> checkout(String id, BookingCard card) async {
    final response = await _auth.accountRequest(
      'POST',
      '/bookings/$id/checkout',
      body: {'method': card.code},
    );
    return Uri.parse(response['url'] as String);
  }

  Future<Booking> create(
    BookingSelection selection, {
    required String visitDate,
    required int partySize,
    String? hotelId,
  }) async {
    final response = await _auth.accountRequest(
      'POST',
      '/bookings',
      body: {
        ...selection.toJson(),
        'visitDate': visitDate,
        'partySize': partySize,
        'hotelId': hotelId,
      },
    );
    return Booking.fromJson(response['booking'] as Map<String, dynamic>);
  }
}
