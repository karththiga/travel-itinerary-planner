import 'package:flutter/material.dart';

import '../data/booking_repository.dart';
import 'booking_checkout.dart';

class BookingHistoryScreen extends StatefulWidget {
  const BookingHistoryScreen({super.key, required this.repository});

  final BookingRepository repository;

  @override
  State<BookingHistoryScreen> createState() => _BookingHistoryScreenState();
}

class _BookingHistoryScreenState extends State<BookingHistoryScreen> {
  late Future<List<Booking>> _bookings = widget.repository.list();

  void _reload() => setState(() => _bookings = widget.repository.list());

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: const Text('My bookings'),
      actions: [
        IconButton(
          onPressed: _reload,
          icon: const Icon(Icons.refresh),
          tooltip: 'Refresh bookings',
        ),
      ],
    ),
    body: SafeArea(
      child: FutureBuilder<List<Booking>>(
        future: _bookings,
        builder: (context, snapshot) {
          if (snapshot.connectionState != ConnectionState.done) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snapshot.hasError) {
            return Center(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const Text('Could not load bookings.'),
                  TextButton(onPressed: _reload, child: const Text('Retry')),
                ],
              ),
            );
          }
          final bookings = snapshot.data!;
          if (bookings.isEmpty) {
            return const Center(child: Text('No bookings yet.'));
          }
          return ListView(
            padding: const EdgeInsets.all(16),
            children: [
              for (final booking in bookings)
                Card(
                  child: ExpansionTile(
                    title: Text(booking.title),
                    subtitle: Text('${booking.visitDate} · ${booking.status}'),
                    children: [
                      Padding(
                        padding: const EdgeInsets.all(16),
                        child: BookingCheckout(
                          booking: booking,
                          repository: widget.repository,
                        ),
                      ),
                    ],
                  ),
                ),
            ],
          );
        },
      ),
    ),
  );
}
