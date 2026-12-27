import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:mobile/app/travel_app.dart';
import 'package:mobile/features/preferences/presentation/preference_screen.dart';
import 'package:mobile/app/splash_screen.dart';

void main() {
  setUp(() => FlutterSecureStorage.setMockInitialValues({}));

  for (final expired in [true, false]) {
    testWidgets(
      'Removed session returns to login (locally expired: $expired)',
      (tester) async {
        const storage = FlutterSecureStorage();
        await storage.write(
          key: 'explorelanka.session',
          value: jsonEncode({
            'token': 'previous-token',
            'expiresAt': DateTime.now()
                .add(Duration(hours: expired ? -1 : 1))
                .toIso8601String(),
          }),
        );
        var requests = 0;
        final client = MockClient((request) async {
          requests++;
          expect(request.url.path, '/api/auth/me');
          expect(request.headers['authorization'], 'Bearer previous-token');
          return http.Response('', 401);
        });
        addTearDown(client.close);
        await tester.pumpWidget(TravelApp(client: client));
        await tester.pump(SplashScreen.duration);
        await tester.pumpAndSettle();
        expect(find.widgetWithText(FilledButton, 'Log in'), findsOneWidget);
        expect(requests, expired ? 0 : 1);
        expect(await storage.read(key: 'explorelanka.session'), isNull);
      },
    );
  }

  testWidgets('Forgot password requests a code and returns to login', (
    tester,
  ) async {
    final requests = <String>[];
    const code = 'abcdefghijklmnopqrstuvwxyz123456';
    final client = MockClient((request) async {
      requests.add(request.url.path);
      final fields = jsonDecode(request.body);
      if (request.url.path.endsWith('/forgot-password')) {
        expect(fields, {'email': 'traveler@example.com'});
        return http.Response('', 202);
      }
      expect(fields, {
        'email': 'traveler@example.com',
        'code': code,
        'password': 'newTravel99',
      });
      return http.Response('', 204);
    });
    addTearDown(client.close);
    await tester.pumpWidget(TravelApp(client: client));
    await tester.pump(SplashScreen.duration);
    await tester.pumpAndSettle();

    Future<void> press(String label) async {
      final button = find.text(label);
      await tester.ensureVisible(button);
      await tester.tap(button);
      await tester.pumpAndSettle();
    }

    Finder field(String label) => find.widgetWithText(TextFormField, label);
    await tester.enterText(field('Email'), 'traveler@example.com');
    await press('Forgot password?');
    await press('Send reset code');
    await tester.enterText(field('Reset code'), code);
    await tester.enterText(field('New password'), 'newTravel99');
    await tester.enterText(field('Confirm new password'), 'mismatch');
    await press('Update password');
    expect(find.text('Passwords do not match.'), findsOneWidget);
    expect(requests, ['/api/auth/forgot-password']);
    await tester.enterText(field('Confirm new password'), 'newTravel99');
    await press('Update password');
    expect(requests, ['/api/auth/forgot-password', '/api/auth/reset-password']);
    expect(
      find.text('Password updated. Sign in with your new password.'),
      findsOneWidget,
    );
  });

  testWidgets('Signup and login lead to home and logout returns to login', (
    tester,
  ) async {
    var signedUp = false;
    var credentials = {'email': 'test@example.com', 'password': 'travel99'};
    var profile = {
      'fullName': 'Amara Perera',
      'phoneNumber': '+94771234567',
      'email': credentials['email']!,
    };
    final bookmarks = <String>{};
    const firstPlace = {
      '_id': '0123456789abcdef01234567',
      'name': 'Delft Island',
      'category': 'Nature',
    };
    const alternatePlace = {
      '_id': '0123456789abcdef01234568',
      'name': 'North Coast',
      'latitude': 9.7,
      'longitude': 80.0,
      'category': 'Nature',
    };
    var recommendationRequests = 0;
    final feedback = <http.Request>[];
    var restoreRequests = 0;
    Map<String, dynamic> plan({
      String? date,
      int day = 1,
      String status = 'planned',
      int version = 1,
    }) => {
      'version': version,
      'travel': 'estimate',
      'lunch': {'start': 750, 'end': 810},
      'days': [
        for (final number in [1, 2])
          {
            'day': number,
            'date': date == null ? null : '2099-01-0$number',
            'activities': [
              if (number == day)
                {
                  'id': 'act-1',
                  'attractionId': alternatePlace['_id'],
                  'start': 510,
                  'end': 600,
                  'travelMinutes': null,
                  'status': status,
                },
            ],
          },
      ],
    };
    Map<String, dynamic>? savedTrip;
    Map<String, dynamic>? booking;
    final itinerarySelection = {
      'type': 'itinerary',
      'attractionIds': [alternatePlace['_id']],
      'tripDays': 2,
    };
    Map<String, dynamic> session() => {
      'token': 'token',
      'expiresIn': 3600,
      'user': profile,
    };
    final client = MockClient((request) async {
      switch (request.url.path) {
        case '/api/auth/signup':
          expect(jsonDecode(request.body), {
            ...credentials,
            'fullName': 'Amara Perera',
            'phoneNumber': '077 123 4567',
          });
          signedUp = true;
          return http.Response(jsonEncode(session()), 201);
        case '/api/auth/login':
          expect(jsonDecode(request.body), credentials);
          return signedUp
              ? http.Response(jsonEncode(session()), 200)
              : http.Response(
                  jsonEncode({'message': 'Invalid email or password.'}),
                  401,
                );
        case '/api/auth/me':
          expect(request.headers['authorization'], 'Bearer token');
          if (request.method == 'GET') {
            restoreRequests++;
            return restoreRequests == 1
                ? http.Response('', 503)
                : http.Response(jsonEncode({'user': profile}), 200);
          }
          expect(request.method, 'PATCH');
          expect(jsonDecode(request.body), {
            'fullName': 'Amara Silva',
            'phoneNumber': '0712345678',
            'email': 'amara@example.com',
            'currentPassword': 'travel99',
            'newPassword': 'lanka987',
          });
          profile = {
            'fullName': 'Amara Silva',
            'phoneNumber': '+94712345678',
            'email': 'amara@example.com',
          };
          credentials = {'email': profile['email']!, 'password': 'lanka987'};
          return http.Response(jsonEncode({'user': profile}), 200);
        case '/api/auth/me/bookmarks':
          expect(request.headers['authorization'], 'Bearer token');
          if (request.method == 'GET') {
            return http.Response(
              jsonEncode({'bookmarks': bookmarks.toList()}),
              200,
            );
          }
          expect(request.method, 'PUT');
          final body = jsonDecode(request.body) as Map<String, dynamic>;
          final key = body['key'] as String;
          if (body['saved'] == true) {
            bookmarks.add(key);
          } else {
            bookmarks.remove(key);
          }
          return http.Response('', 204);
        case '/api/auth/me/booking-hotels':
          expect(request.method, 'POST');
          expect(request.headers['authorization'], 'Bearer token');
          expect(jsonDecode(request.body), itinerarySelection);
          return http.Response(
            '{"hotels":[{"_id":"hotel","name":"North Coast Hotel","district":"Jaffna","nightlyRateMinor":750000}]}',
            200,
          );
        case '/api/auth/me/bookings':
          expect(request.headers['authorization'], 'Bearer token');
          if (request.method == 'GET') {
            return http.Response(
              jsonEncode({
                'bookings': [?booking],
              }),
              200,
            );
          }
          expect(request.method, 'POST');
          final body = jsonDecode(request.body) as Map<String, dynamic>;
          expect(body, {
            ...itinerarySelection,
            'visitDate': matches(r'^\d{4}-\d{2}-\d{2}$'),
            'partySize': 2,
            'hotelId': 'hotel',
          });
          booking = {
            '_id': 'booking-reference',
            'attractionName': 'North Coast itinerary',
            'visitDate': body['visitDate'],
            'partySize': body['partySize'],
            'status': 'pending',
            'pricing': {
              'currency': 'LKR',
              'demo': true,
              'admission': [
                {'name': 'North Coast', 'unit': 5000, 'subtotal': 10000},
              ],
              'platformFee': 2500,
              'lodging': {
                'nightlyRateMinor': 750000,
                'nights': 1,
                'subtotal': 750000,
              },
              'total': 762500,
            },
            'itinerary': {
              'tripDays': 2,
              'stops': [
                {'day': 1, 'name': 'North Coast'},
              ],
            },
            'hotel': {
              'name': 'North Coast Hotel',
              'checkoutDate': '2099-01-02',
            },
          };
          return http.Response(jsonEncode({'booking': booking}), 200);
        case '/api/auth/me/bookings/booking-reference/demo-payment':
          expect(request.method, 'POST');
          expect(jsonDecode(request.body), {'method': 'VISA'});
          expect(request.headers['authorization'], 'Bearer token');
          booking!['status'] = 'confirmed';
          booking!['payment'] = {'state': 'paid'};
          return http.Response(jsonEncode({'booking': booking}), 200);
        case '/api/auth/me/trips':
          expect(request.headers['authorization'], 'Bearer token');
          if (request.method == 'GET') {
            return http.Response(
              jsonEncode({
                'trips': [?savedTrip],
              }),
              200,
            );
          }
          expect(request.method, 'POST');
          final body = jsonDecode(request.body) as Map<String, dynamic>;
          expect(body['attractionIds'], [alternatePlace['_id']]);
          expect(body['preferences'], {
            'interests': ['Nature'],
            'tripDays': 2,
            'budget': 25000,
            'groupType': 'Family',
            'transport': 'Car',
            'groupSize': 5,
          });
          savedTrip = {
            'id': 'saved-trip',
            'preferences': body['preferences'],
            'stops': [alternatePlace],
            'itinerary': plan(),
          };
          return http.Response(jsonEncode({'trip': savedTrip}), 200);
        case '/api/itineraries':
          expect(jsonDecode(request.body)['attractionIds'], [
            alternatePlace['_id'],
          ]);
          return http.Response(jsonEncode({'itinerary': plan()}), 200);
        case '/api/auth/me/trips/saved-trip' when request.method == 'PATCH':
          expect(jsonDecode(request.body), {'startDate': isA<String>()});
          savedTrip!['itinerary'] = plan(date: 'set', version: 2);
          return http.Response(jsonEncode({'trip': savedTrip}), 200);
        case '/api/auth/me/trips/saved-trip/check':
          return http.Response(
            jsonEncode({
              'trip': savedTrip,
              'disruptions': [
                {
                  'type': 'rain',
                  'message': 'Rain likely (90%) at North Coast on 2099-01-01.',
                },
              ],
              'proposal': {
                'id': 'p1',
                'solver': 'cp-sat',
                'changes': [
                  {
                    'type': 'moved',
                    'name': 'North Coast',
                    'fromDay': 1,
                    'toDay': 2,
                    'fromStart': 510,
                    'toStart': 510,
                  },
                ],
                'itinerary': plan(date: 'set', day: 2, version: 3),
              },
            }),
            200,
          );
        case '/api/auth/me/trips/saved-trip/proposals/p1/accept':
          savedTrip!['itinerary'] = plan(date: 'set', day: 2, version: 3);
          return http.Response(jsonEncode({'trip': savedTrip}), 200);
        case '/api/auth/me/trips/saved-trip/activities/act-1':
          expect(jsonDecode(request.body), {'status': 'completed'});
          savedTrip!['itinerary'] = plan(
            date: 'set',
            day: 2,
            status: 'completed',
            version: 4,
          );
          return http.Response(jsonEncode({'trip': savedTrip}), 200);
        case '/api/auth/me/trips/saved-trip':
          expect(request.method, 'DELETE');
          expect(request.headers['authorization'], 'Bearer token');
          savedTrip = null;
          return http.Response('', 204);
        case '/api/auth/logout':
          expect(request.headers['authorization'], 'Bearer token');
          return http.Response('', 204);
        case '/api/recommendations':
          expect(request.method, 'POST');
          final attempt = recommendationRequests++;
          final regenerating = attempt > 0;
          expect(jsonDecode(request.body), {
            'interests': ['Nature'],
            'tripDays': 2,
            'budget': 25000,
            'groupType': 'Family',
            'transport': 'Car',
            'groupSize': 5,
            'excluded': [if (regenerating) firstPlace['_id']],
            'previous': [if (attempt > 1) alternatePlace['_id']],
          });
          return http.Response(
            jsonEncode({
              'recommendations': [
                {
                  'attraction': regenerating ? alternatePlace : firstPlace,
                  'matches': ['Nature'],
                  'discovery': false,
                  if (!regenerating)
                    'context': {
                      'reasons': [
                        'Rain likely (80%) on your dates',
                        'Uncertain fit',
                      ],
                      'uncertain': true,
                      'weather': {
                        'maxRainProbability': 80,
                        'temperatureMax': 27.6,
                      },
                    },
                },
              ],
            }),
            200,
          );
        case '/api/recommendations/feedback':
          expect(request.method, 'POST');
          feedback.add(request);
          return http.Response('{"recorded":1}', 202);
        case '/api/travel-route':
          expect(request.method, 'POST');
          expect(jsonDecode(request.body), {
            'attractionIds': [alternatePlace['_id']],
          });
          return http.Response(
            jsonEncode({
              'stops': [alternatePlace],
            }),
            200,
          );
        case '/api/attractions':
          return http.Response(
            '[{"_id":"bridge","name":"Nine Arch Bridge","location":"Ella","category":"History",'
            '"description":"A railway bridge in the highlands.","estimatedVisitDuration":90,'
            '"openingTime":"08:00","closingTime":"17:00","entryFee":450},'
            '{"name":"Galle Lighthouse","district":"Galle","category":"Culture"},'
            '{"name":"Kankesanthurai Beach","aliases":["KKS Beach"],"freeAdmission":true,"district":"Jaffna","category":"Beach"}]',
            200,
          );
        default:
          fail('Unexpected API request: ${request.url}');
      }
    });
    addTearDown(client.close);
    tester.view.devicePixelRatio = 1;
    tester.view.physicalSize = const Size(390, 844);
    addTearDown(tester.view.resetDevicePixelRatio);
    addTearDown(tester.view.resetPhysicalSize);
    await tester.pumpWidget(TravelApp(client: client));
    expect(find.byType(SplashScreen), findsOneWidget);
    await tester.pump(SplashScreen.duration);
    await tester.pumpAndSettle();

    Finder tab(String name) => find.widgetWithText(NavigationDestination, name);

    Future<void> selectTab(String name) async {
      await tester.tap(tab(name));
      await tester.pumpAndSettle();
    }

    Finder field(String label) => find.widgetWithText(TextFormField, label);

    Future<void> enterCredentials() async {
      await tester.enterText(field('Email'), credentials['email']!);
      await tester.enterText(field('Password'), credentials['password']!);
    }

    Future<void> tapVisible(Finder target) async {
      await tester.ensureVisible(target);
      await tester.tap(target);
      await tester.pumpAndSettle();
    }

    await enterCredentials();
    await tester.tap(find.widgetWithText(FilledButton, 'Log in'));
    await tester.pumpAndSettle();
    expect(find.text('Invalid email or password.'), findsOneWidget);

    await tapVisible(find.text('Sign up'));
    expect(find.text('Create your account'), findsOneWidget);
    await tester.enterText(field('Full name'), 'Amara Perera');
    await tester.enterText(field('Phone number'), '077 123 4567');
    await enterCredentials();
    await tester.enterText(field('Confirm password'), 'different');
    final createAccount = find.widgetWithText(FilledButton, 'Create account');
    await tapVisible(createAccount);
    expect(find.text('Passwords do not match.'), findsOneWidget);
    expect(signedUp, isFalse);
    await tester.enterText(field('Confirm password'), credentials['password']!);
    await tapVisible(createAccount);
    expect(find.text('Discover Sri Lanka'), findsOneWidget);
    for (final name in ['Home', 'Explore', 'Plan', 'Saved', 'Profile']) {
      expect(tab(name), findsOneWidget);
    }
    await tester.tap(find.byTooltip('Save Sigiriya'));
    await selectTab('Saved');
    await tester.tap(find.text('Places'));
    await tester.pumpAndSettle();
    expect(find.text('Sigiriya'), findsOneWidget);
    await tester.tap(find.byTooltip('Remove Sigiriya from Saved'));
    await tester.pumpAndSettle();
    expect(
      find.text('Bookmark a destination to find it here.'),
      findsOneWidget,
    );
    await selectTab('Profile');
    expect(find.text('Amara Perera'), findsWidgets);
    await tester.enterText(field('Full name'), 'Amara Silva');
    await tester.enterText(field('Phone number'), '0712345678');
    await tester.enterText(field('Email address'), 'amara@example.com');
    await tester.enterText(field('Current password'), 'travel99');
    await tester.enterText(field('New password'), 'lanka987');
    await tester.enterText(field('Confirm new password'), 'incorrect');
    await tapVisible(find.text('Save changes'));
    expect(find.text('Passwords do not match.'), findsOneWidget);
    await tester.enterText(field('Confirm new password'), 'lanka987');
    await tapVisible(find.text('Save changes'));
    expect(find.text('Profile updated.'), findsOneWidget);
    expect(find.text('Amara Silva'), findsWidgets);
    await tester.tap(find.text('Log out'));
    await tester.pumpAndSettle();

    await enterCredentials();
    await tester.tap(find.widgetWithText(FilledButton, 'Log in'));
    await tester.pumpAndSettle();
    final feed = find.byKey(const ValueKey('home-feed'));
    await tester.drag(feed, const Offset(0, -245));
    await tester.pumpAndSettle();
    await tester.tap(find.text('History'));
    await tester.pumpAndSettle();
    expect(find.text('Nine Arch Bridge'), findsOneWidget);
    expect(find.text('Galle Lighthouse'), findsNothing);
    await tester.tap(find.widgetWithText(TextButton, 'View details'));
    await tester.pumpAndSettle();
    expect(find.text('Attraction details'), findsOneWidget);
    await tester.pageBack();
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Back'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Wildlife'));
    await tester.pumpAndSettle();
    expect(find.text('Wilpattu National Park'), findsOneWidget);
    await tester.pageBack();
    await tester.pumpAndSettle();
    await selectTab('Explore');
    expect(find.text('Explore Sri Lanka'), findsOneWidget);
    expect(find.text('Galle Lighthouse'), findsOneWidget);
    expect(find.text('Entry · Price not listed'), findsWidgets);
    expect(find.text('Entry · LKR 450.00'), findsOneWidget);
    await tester.tap(find.widgetWithText(ChoiceChip, 'History'));
    await tester.pumpAndSettle();
    expect(find.text('Galle Lighthouse'), findsNothing);
    expect(find.text('Estimated visit: 1 hr 30 min'), findsOneWidget);
    await tester.tap(find.text('View details'));
    await tester.pumpAndSettle();
    expect(find.text('A railway bridge in the highlands.'), findsOneWidget);
    expect(find.text('Opens 08:00 · Closes 17:00'), findsOneWidget);
    expect(find.text('LKR 450.00'), findsOneWidget);
    final save = find.text('Save Attraction');
    await tester.ensureVisible(save);
    await tester.tap(save);
    await tester.pumpAndSettle();
    expect(find.text('Remove from Saved'), findsOneWidget);
    expect(bookmarks, {'attraction:bridge'});
    await tester.pumpWidget(const SizedBox.shrink());
    await tester.pumpWidget(TravelApp(client: client));
    await tester.pump(SplashScreen.duration);
    await tester.pumpAndSettle();
    expect(find.text('Could not verify your saved sign-in.'), findsOneWidget);
    expect(find.widgetWithText(FilledButton, 'Log in'), findsNothing);
    await tester.tap(find.widgetWithText(FilledButton, 'Retry'));
    await tester.pumpAndSettle();
    expect(restoreRequests, 2);
    await selectTab('Saved');
    await tester.tap(find.text('Places'));
    await tester.pumpAndSettle();
    expect(find.text('Nine Arch Bridge'), findsOneWidget);
    await tester.tap(find.text('View details'));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.text('Remove from Saved'));
    await tester.tap(find.text('Remove from Saved'));
    await tester.pumpAndSettle();
    await tester.pageBack();
    await tester.pumpAndSettle();
    expect(find.text('Nine Arch Bridge'), findsNothing);
    expect(bookmarks, isEmpty);
    await selectTab('Explore');
    await tester.tap(find.widgetWithText(ChoiceChip, 'All'));
    await tester.pumpAndSettle();
    expect(find.text('Galle Lighthouse'), findsOneWidget);
    await tester.enterText(find.byType(EditableText), 'KKS Beach');
    await tester.pumpAndSettle();
    expect(find.text('Kankesanthurai Beach'), findsOneWidget);
    expect(find.text('Entry · Free'), findsOneWidget);
    expect(find.text('Galle Lighthouse'), findsNothing);
    final photo = tester.widget<Image>(
      find.byWidgetPredicate(
        (widget) =>
            widget is Image &&
            widget.semanticLabel == 'Illustration of Kankesanthurai Beach',
      ),
    );
    expect(
      (photo.image as AssetImage).assetName,
      'assets/images/kks-beach.jpg',
    );
    await tester.tap(find.widgetWithText(TextButton, 'View details'));
    await tester.pumpAndSettle();
    expect(find.text('Destination illustration'), findsOneWidget);
    expect(find.text('45–90 min'), findsOneWidget);
    expect(find.text('Before you go'), findsOneWidget);
    await tester.pageBack();
    await tester.pumpAndSettle();
    expect(find.text('KKS Beach'), findsOneWidget);
    expect(find.text('Kankesanthurai Beach'), findsOneWidget);
    await tester.tap(find.byTooltip('Back'));
    await tester.pumpAndSettle();
    await tester.drag(feed, const Offset(0, 245));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Plan My Trip'));
    await tester.pumpAndSettle();
    expect(find.text('Plan Your Trip'), findsOneWidget);
    await tester.tap(find.text('Nature'));
    await tester.tap(find.byTooltip('Add a day'));
    await tester.enterText(
      find.descendant(
        of: find.byType(PreferenceScreen),
        matching: find.byType(TextField),
      ),
      '25,000',
    );
    FocusManager.instance.primaryFocus?.unfocus();
    await tester.pumpAndSettle();
    final planScroll = find
        .descendant(
          of: find.byType(PreferenceScreen),
          matching: find.byType(Scrollable),
        )
        .first;
    final family = find.widgetWithText(OutlinedButton, 'Family');
    await tester.scrollUntilVisible(family, 160, scrollable: planScroll);
    await tester.pumpAndSettle();
    await tester.tap(family);
    await tester.pumpAndSettle();
    expect(find.text('4 travellers'), findsOneWidget);
    await tester.tap(find.byTooltip('Add a traveller'));
    await tester.pumpAndSettle();
    expect(find.text('5 travellers'), findsOneWidget);
    final car = find.widgetWithText(OutlinedButton, 'Car');
    await tester.scrollUntilVisible(car, 160, scrollable: planScroll);
    await tester.pumpAndSettle();
    await tester.tap(car);
    final preview = find.widgetWithText(FilledButton, 'Find recommendations');
    await tester.scrollUntilVisible(preview, 120, scrollable: planScroll);
    await tester.pumpAndSettle();
    await tester.tap(preview);
    await tester.pumpAndSettle();
    expect(find.text('Recommended for You'), findsOneWidget);
    expect(find.text('2 Days'), findsOneWidget);
    expect(find.text('LKR 25000.00'), findsOneWidget);
    expect(find.text('Matches your nature interest'), findsOneWidget);
    expect(find.text('5 travellers'), findsOneWidget);
    expect(find.text('Uncertain fit'), findsOneWidget);
    expect(find.text('Rain 80% · 28°C'), findsOneWidget);
    expect(find.text('Rain likely (80%) on your dates'), findsOneWidget);
    await tester.scrollUntilVisible(
      find.text('Weather data by Open-Meteo.com'),
      160,
      scrollable: find.byType(Scrollable).last,
    );
    await tester.pumpAndSettle();
    expect(find.text('Weather data by Open-Meteo.com'), findsOneWidget);
    await tester.ensureVisible(find.byTooltip('Save attraction'));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Save attraction'));
    await tester.pumpAndSettle();
    expect(bookmarks, contains("attraction:${firstPlace['_id']}"));
    await tester.ensureVisible(find.byTooltip('Good suggestion'));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Good suggestion'));
    await tester.pumpAndSettle();
    expect(find.text('Thanks for your feedback'), findsOneWidget);
    final rated = feedback.last;
    expect(rated.headers['authorization'], 'Bearer token');
    expect(jsonDecode(rated.body)['events'], [
      {'attractionId': firstPlace['_id'], 'action': 'like'},
    ]);
    expect(jsonDecode(rated.body)['preferences']['groupSize'], 5);
    // Thumbs down asks why; dismissing the sheet sends nothing.
    final sentBefore = feedback.length;
    await tester.tap(find.byTooltip('Not for me'));
    await tester.pumpAndSettle();
    expect(find.text('Why is this not for you?'), findsOneWidget);
    await tester.tapAt(const Offset(10, 10));
    await tester.pumpAndSettle();
    expect(feedback.length, sentBefore);
    await tester.tap(find.byTooltip('Not for me'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Already visited'));
    await tester.pumpAndSettle();
    expect(find.text('Why is this not for you?'), findsNothing);
    expect(jsonDecode(feedback.last.body)['events'], [
      {'attractionId': firstPlace['_id'], 'action': 'visited'},
    ]);
    await tester.tap(find.text('Remove suggestion'));
    await tester.pumpAndSettle();
    expect(find.text('Delft Island'), findsNothing);
    await tester.tap(find.text('Regenerate suggestions'));
    await tester.pumpAndSettle();
    expect(find.text('North Coast'), findsOneWidget);
    await tester.scrollUntilVisible(
      find.text('Added 1 new suggestion.'),
      160,
      scrollable: find.byType(Scrollable).last,
    );
    expect(find.text('Added 1 new suggestion.'), findsOneWidget);
    await tapVisible(find.text('Regenerate suggestions'));
    expect(
      find.text(
        'No new attractions match these preferences. Try changing your interests or budget.',
      ),
      findsOneWidget,
    );
    final createRoute = find.widgetWithText(
      FilledButton,
      'Create My Travel Route',
    );
    await tester.ensureVisible(createRoute);
    await tester.pumpAndSettle();
    await tester.tap(createRoute);
    await tester.pumpAndSettle();
    expect(find.text('Your Sri Lanka Adventure'), findsOneWidget);
    await tester.tap(find.byTooltip('Save trip'));
    await tester.pumpAndSettle();
    expect(savedTrip, isNotNull);
    expect(find.text('North Coast'), findsOneWidget);
    expect(find.text('Day 2 · Free day'), findsOneWidget);
    await tester.tap(find.text('Day 1 · Nature'));
    await tester.pumpAndSettle();
    expect(find.text('Entry · Price not listed'), findsOneWidget);
    await tester.pageBack();
    await tester.pumpAndSettle();
    await tapVisible(find.widgetWithText(OutlinedButton, 'Book itinerary'));
    expect(find.text('Day 1'), findsOneWidget);
    expect(find.text('Day 2'), findsOneWidget);
    expect(find.text('Free day'), findsOneWidget);
    await tapVisible(find.text('Choose trip start date'));
    await tester.tap(find.text('OK'));
    await tester.pumpAndSettle();
    await tester.enterText(field('Party size'), '2');
    await tapVisible(find.text('Confirm itinerary'));
    final withHotel = find.widgetWithText(
      FilledButton,
      'Review charges with hotel',
    );
    expect(tester.widget<FilledButton>(withHotel).onPressed, isNull);
    expect(find.text('Review charges without hotel'), findsOneWidget);
    await tapVisible(find.text('North Coast Hotel'));
    expect(tester.widget<FilledButton>(withHotel).onPressed, isNotNull);
    expect(find.text('Review charges without hotel'), findsOneWidget);
    await tapVisible(withHotel);
    expect(find.text('Status: pending'), findsOneWidget);
    expect(find.text('Reference: booking-reference'), findsOneWidget);
    expect(find.text('Platform charge · LKR 25.00'), findsOneWidget);
    expect(
      find.text('Hotel · LKR 7500.00 × 1 night · LKR 7500.00'),
      findsOneWidget,
    );
    expect(find.text('Total · LKR 7625.00'), findsOneWidget);
    await tapVisible(find.byIcon(Icons.credit_card_outlined));
    expect(find.text('Mastercard').hitTestable(), findsOneWidget);
    await tapVisible(find.text('Visa').last);
    await tapVisible(find.text('Continue to card payment'));
    await tapVisible(find.text('Confirm payment'));
    expect(find.text('Enter a 16-digit card number.'), findsOneWidget);
    await tester.enterText(field('Cardholder name'), 'Alex Traveler');
    await tester.enterText(field('Card number'), '4111 1111 1111 1111');
    await tester.enterText(field('Expiry date'), '12/99');
    await tester.enterText(field('Security code (CVV)'), '123');
    await tapVisible(find.text('Confirm payment'));
    expect(find.text('Status: confirmed'), findsOneWidget);
    await tapVisible(find.text('View my bookings'));
    expect(find.text('My bookings'), findsOneWidget);
    await tapVisible(find.text('North Coast itinerary'));
    expect(find.text('Day 1'), findsOneWidget);
    expect(find.text('Day 2'), findsOneWidget);
    expect(find.text('Free day'), findsOneWidget);
    await tester.pageBack();
    await tester.pumpAndSettle();

    final fullItinerary = find.widgetWithText(
      FilledButton,
      'View Full Itinerary',
    );
    await tester.ensureVisible(fullItinerary);
    await tester.pumpAndSettle();
    await tester.tap(fullItinerary);
    await tester.pumpAndSettle();
    expect(find.text('My Itinerary'), findsOneWidget);
    expect(find.textContaining('North Coast'), findsOneWidget);
    await tester.tap(find.text('Day 2'));
    await tester.pumpAndSettle();
    expect(find.text('No attractions scheduled for this day.'), findsOneWidget);
    await tester.tap(find.text('Day 1'));
    await tester.pumpAndSettle();
    final mapButton = find.text('View Route on Map');
    await tester.ensureVisible(mapButton);
    await tester.tap(mapButton);
    await tester.pumpAndSettle();
    expect(find.text('Day 1 — Route Preview'), findsOneWidget);
    expect(find.text('North Coast'), findsOneWidget);
    await tester.tap(find.byTooltip('Expand map'));
    await tester.pumpAndSettle();
    expect(find.byTooltip('Exit expanded map'), findsOneWidget);
    await tester.tap(find.byTooltip('Reset map view'));
    await tester.tap(find.byTooltip('Exit expanded map'));
    await tester.pumpAndSettle();
    expect(find.text('Stops in order'), findsOneWidget);
    await tester.pageBack();
    await tester.pumpAndSettle();
    await tester.pageBack();
    await tester.pumpAndSettle();
    await tester.pageBack();
    await tester.pumpAndSettle();
    await tester.pageBack();
    await tester.pumpAndSettle();
    expect(find.text('Plan Your Trip'), findsOneWidget);
    await tester.tap(find.byTooltip('Back'));
    await tester.pumpAndSettle();
    expect(find.text('Discover Sri Lanka'), findsOneWidget);
    await selectTab('Saved');
    expect(find.text('Saved Trips'), findsOneWidget);
    await tester.tap(find.text('North Coast itinerary'));
    await tester.pumpAndSettle();
    expect(find.text('Your Sri Lanka Adventure'), findsOneWidget);
    expect(find.text('North Coast'), findsOneWidget);
    // Following a saved trip: set a date, repair after rain, and check off a visit (ADAPT-01).
    await tapVisible(find.text('Start this trip'));
    await tester.tap(find.text('OK'));
    await tester.pumpAndSettle();
    expect(find.text('My Itinerary'), findsOneWidget);
    expect(find.textContaining('— North Coast'), findsOneWidget);
    await tester.tap(find.byTooltip('Check for changes'));
    await tester.pumpAndSettle();
    expect(find.text('Plan changed'), findsOneWidget);
    expect(
      find.text('Rain likely (90%) at North Coast on 2099-01-01.'),
      findsOneWidget,
    );
    expect(find.text('North Coast: Day 1 08:30 → Day 2 08:30'), findsOneWidget);
    await tester.tap(find.text('Apply changes'));
    await tester.pumpAndSettle();
    expect(find.text('Plan updated.'), findsOneWidget);
    expect(find.text('No attractions scheduled for this day.'), findsOneWidget);
    await tester.tap(find.text('Day 2'));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Update North Coast'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Mark done'));
    await tester.pumpAndSettle();
    expect(find.widgetWithText(Chip, 'Done'), findsOneWidget);
    await tester.pageBack();
    await tester.pumpAndSettle();
    expect(find.text('Follow this trip'), findsOneWidget);
    expect(find.text('Day 1 · Free day'), findsOneWidget);
    await tester.pageBack();
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Remove North Coast itinerary'));
    await tester.pumpAndSettle();
    expect(find.text('North Coast itinerary'), findsNothing);
    expect(savedTrip, isNull);
    await selectTab('Profile');
    await tester.tap(find.text('Log out'));
    await tester.pumpAndSettle();
    expect(find.widgetWithText(FilledButton, 'Log in'), findsOneWidget);
    await tester.pumpWidget(const SizedBox.shrink());
    await tester.pumpWidget(TravelApp(client: client));
    await tester.pump(SplashScreen.duration);
    await tester.pumpAndSettle();
    expect(find.widgetWithText(FilledButton, 'Log in'), findsOneWidget);
    expect(restoreRequests, 2);
  });
}
