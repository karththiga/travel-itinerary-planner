import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../auth/data/auth_repository.dart';
import '../data/booking_repository.dart';
import 'booking_card_form.dart';
import 'booking_itinerary.dart';

class BookingCheckout extends StatefulWidget {
  const BookingCheckout({
    super.key,
    required this.booking,
    required this.repository,
  });

  final Booking booking;
  final BookingRepository repository;

  @override
  State<BookingCheckout> createState() => _BookingCheckoutState();
}

class _BookingCheckoutState extends State<BookingCheckout> {
  late Booking _booking = widget.booking;
  BookingCard? _card;
  bool _busy = false;
  String? _message;

  Future<void> _run(Future<void> Function() action) async {
    setState(() {
      _busy = true;
      _message = null;
    });
    try {
      await action();
    } on AuthException catch (error) {
      if (mounted) setState(() => _message = error.message);
    } catch (_) {
      if (mounted) {
        setState(() => _message = 'Could not update the booking. Try again.');
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _refresh() => _run(() async {
    final booking = await widget.repository.review(_booking.id);
    if (mounted) setState(() => _booking = booking);
  });

  Future<void> _pay(BookingCard card) async {
    if (_booking.pricing?.demo == true) {
      final approved = await showDialog<bool>(
        context: context,
        builder: (_) => BookingCardForm(card: card),
      );
      if (!mounted || approved != true) return;
      await _run(() async {
        final booking = await widget.repository.completeDemo(_booking.id, card);
        if (mounted) setState(() => _booking = booking);
      });
      return;
    }
    await _run(() async {
      final url = await widget.repository.checkout(_booking.id, card);
      if (url.scheme != 'https' ||
          !await launchUrl(url, mode: LaunchMode.externalApplication)) {
        throw const FormatException('Checkout URL could not be opened');
      }
      if (mounted) {
        setState(
          () => _message =
              'After paying, return here and check your payment status.',
        );
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    final pricing = _booking.pricing;
    final state = _booking.paymentState;
    final canPay =
        _booking.status == 'pending' &&
        (state == null || ['ready', 'failed', 'cancelled'].contains(state));
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        BookingSummary(booking: _booking),
        if (pricing != null) ...[
          const SizedBox(height: 12),
          Text(
            'Charges for ${_booking.partySize} traveler(s)',
            style: Theme.of(context).textTheme.titleMedium,
          ),
          for (final line in pricing.admission)
            Text(
              '${line.name} · ${switch (line.subtotal) {
                null => 'Admission price unavailable',
                0 => 'Free',
                final int amount => pricing.format(amount),
              }}',
            ),
          if (pricing.admission.any((line) => line.subtotal == null))
            const Text(
              'Unlisted admission fees may be payable at the attraction.',
            ),
          if (pricing.lodging case final lodging?)
            Text(
              'Hotel${lodging.sample ? ' (sample)' : ''} · '
              '${pricing.format(lodging.nightlyRateMinor)} × ${lodging.nights} '
              '${lodging.nights == 1 ? 'night' : 'nights'} · '
              '${pricing.format(lodging.subtotal)}',
            )
          else if (_booking.hotelName != null)
            const Text(
              'Hotel charges are handled separately for this booking.',
            ),
          Text('Platform charge · ${pricing.format(pricing.platformFee)}'),
          Text(
            'Total · ${pricing.format(pricing.total)}',
            style: Theme.of(context).textTheme.titleMedium,
          ),
        ],
        if (state != null)
          Text('Payment · ${state == 'ready' ? 'Awaiting payment' : state}'),
        if (_message case final message?) Text(message),
        if (_busy) const LinearProgressIndicator(),
        if (canPay && pricing != null) ...[
          const SizedBox(height: 16),
          DropdownButtonFormField<BookingCard>(
            initialValue: _card,
            decoration: const InputDecoration(
              labelText: 'Card payment',
              prefixIcon: Icon(Icons.credit_card_outlined),
            ),
            hint: const Text('Select card type'),
            items: [
              for (final card in BookingCard.values)
                DropdownMenuItem(value: card, child: Text(card.label)),
            ],
            onChanged: _busy ? null : (card) => setState(() => _card = card),
          ),
          const SizedBox(height: 8),
          FilledButton(
            onPressed: _busy || _card == null ? null : () => _pay(_card!),
            child: const Text('Continue to card payment'),
          ),
        ],
        if (_booking.status == 'pending')
          TextButton(
            onPressed: _busy ? null : _refresh,
            child: Text(
              pricing == null ? 'Review charges' : 'Check payment status',
            ),
          ),
      ],
    );
  }
}

class BookingSummary extends StatelessWidget {
  const BookingSummary({super.key, required this.booking});

  final Booking booking;

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      Text('Status: ${booking.status}'),
      Text('Reference: ${booking.id}'),
      Text('Date: ${booking.visitDate} · Party of ${booking.partySize}'),
      if (booking.tripDays case final tripDays?)
        BookingItinerary(tripDays: tripDays, dayStops: booking.dayStops),
      if (booking.hotelName case final hotel?)
        Text('$hotel · Check-out ${booking.checkoutDate}'),
    ],
  );
}
