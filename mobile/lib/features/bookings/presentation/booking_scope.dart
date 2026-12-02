import 'package:flutter/widgets.dart';

import '../data/booking_repository.dart';

class BookingScope extends InheritedWidget {
  const BookingScope({
    super.key,
    required this.repository,
    required super.child,
  });

  final BookingRepository repository;

  static BookingRepository? maybeOf(BuildContext context) =>
      context.dependOnInheritedWidgetOfExactType<BookingScope>()?.repository;

  @override
  bool updateShouldNotify(BookingScope oldWidget) =>
      repository != oldWidget.repository;
}
