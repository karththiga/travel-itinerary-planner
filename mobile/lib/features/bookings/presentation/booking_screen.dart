import 'package:flutter/material.dart';

import '../../auth/data/auth_repository.dart';
import '../data/booking_repository.dart';
import 'booking_history_screen.dart';
import 'booking_checkout.dart';
import 'booking_itinerary.dart';

class BookingScreen extends StatefulWidget {
  const BookingScreen({
    super.key,
    required this.repository,
    required this.selection,
    required this.title,
    this.dayStops = const {},
  });

  final BookingRepository repository;
  final BookingSelection selection;
  final String title;
  final Map<int, List<String>> dayStops;

  @override
  State<BookingScreen> createState() => _BookingScreenState();
}

class _BookingScreenState extends State<BookingScreen> {
  final _form = GlobalKey<FormState>();
  final _party = TextEditingController(text: '1');
  Future<List<BookingHotel>>? _hotels;
  BookingHotel? _hotel;
  DateTime? _date;
  bool _reviewed = false;
  bool _submitting = false;
  String? _error;
  Booking? _booking;

  DateTime get _today => DateUtils.dateOnly(
    DateTime.now().toUtc().add(const Duration(hours: 5, minutes: 30)),
  );

  DateTime _checkout(DateTime date) {
    final nights = ((widget.selection.tripDays ?? 1) - 1).clamp(1, 364);
    return DateTime(date.year, date.month, date.day + nights);
  }

  String _dateText(DateTime date) =>
      '${date.year.toString().padLeft(4, '0')}-'
      '${date.month.toString().padLeft(2, '0')}-'
      '${date.day.toString().padLeft(2, '0')}';

  @override
  void dispose() {
    _party.dispose();
    super.dispose();
  }

  Future<void> _pickDate() async {
    final today = _today;
    final picked = await showDatePicker(
      context: context,
      initialDate: _date == null || _date!.isBefore(today) ? today : _date,
      firstDate: today,
      lastDate: DateTime(today.year + 2, today.month, today.day),
    );
    if (mounted && picked != null) setState(() => _date = picked);
  }

  bool _validate() {
    final formValid = _form.currentState!.validate();
    setState(() => _error = _date == null ? 'Choose a date.' : null);
    return formValid && _date != null;
  }

  void _review() {
    if (!_validate()) return;
    setState(() {
      _reviewed = true;
      _hotels = widget.repository.hotels(widget.selection);
    });
  }

  Future<void> _submit({String? hotelId}) async {
    if (!_validate()) return;
    setState(() => _submitting = true);
    try {
      final booking = await widget.repository.create(
        widget.selection,
        visitDate: _dateText(_date!),
        partySize: int.parse(_party.text),
        hotelId: hotelId,
      );
      if (mounted) setState(() => _booking = booking);
    } on AuthException catch (error) {
      if (mounted) setState(() => _error = error.message);
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  Widget _hotelOptions() => FutureBuilder<List<BookingHotel>>(
    future: _hotels,
    builder: (context, snapshot) {
      if (snapshot.connectionState != ConnectionState.done) {
        return const LinearProgressIndicator();
      }
      if (snapshot.hasError) {
        return ListTile(
          contentPadding: EdgeInsets.zero,
          title: const Text('Hotels could not be loaded.'),
          trailing: TextButton(
            onPressed: _submitting ? null : _review,
            child: const Text('Retry'),
          ),
        );
      }
      final hotels = snapshot.data!;
      if (hotels.isEmpty) {
        return const Text('No hotels are listed for these stops.');
      }
      return Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          for (final hotel in hotels)
            ListTile(
              enabled: !_submitting,
              contentPadding: EdgeInsets.zero,
              title: Text(hotel.name),
              subtitle: Text(
                '${hotel.district}'
                '${hotel.nightlyRateMinor == null ? '' : ' · ${formatBookingAmount(hotel.nightlyRateMinor!)} per night'}'
                '${hotel.sample ? ' (sample)' : ''}',
              ),
              selected: _hotel?.id == hotel.id,
              trailing: Icon(
                _hotel?.id == hotel.id
                    ? Icons.check_circle
                    : Icons.circle_outlined,
              ),
              onTap: () => setState(() => _hotel = hotel),
            ),
          if (_hotel != null) ...[
            if (_date case final date?)
              Text(
                'Check-in ${_dateText(date)} · Check-out ${_dateText(_checkout(date))}',
              ),
            TextButton(
              onPressed: _submitting
                  ? null
                  : () => setState(() => _hotel = null),
              child: const Text('Remove hotel'),
            ),
          ],
        ],
      );
    },
  );

  @override
  Widget build(BuildContext context) {
    final itinerary = widget.selection.isItinerary;
    final booking = _booking;
    return Scaffold(
      appBar: AppBar(
        title: Text(itinerary ? 'Book itinerary' : 'Book attraction'),
      ),
      body: SafeArea(
        child: Form(
          key: _form,
          child: ListView(
            padding: const EdgeInsets.all(20),
            children: [
              Text(
                widget.title,
                style: Theme.of(context).textTheme.headlineSmall,
              ),
              const SizedBox(height: 16),
              if (booking != null) ...[
                BookingCheckout(
                  booking: booking,
                  repository: widget.repository,
                ),
                const SizedBox(height: 16),
                FilledButton(
                  onPressed: () => Navigator.of(context).pushReplacement(
                    MaterialPageRoute<void>(
                      builder: (_) =>
                          BookingHistoryScreen(repository: widget.repository),
                    ),
                  ),
                  child: const Text('View my bookings'),
                ),
              ] else ...[
                const Text(
                  'Choose your booking details, then review the charges before paying.',
                ),
                if (widget.selection.tripDays case final tripDays?) ...[
                  const SizedBox(height: 16),
                  BookingItinerary(
                    tripDays: tripDays,
                    dayStops: widget.dayStops,
                  ),
                ],
                const SizedBox(height: 12),
                OutlinedButton.icon(
                  onPressed: _submitting ? null : _pickDate,
                  icon: const Icon(Icons.calendar_today),
                  label: Text(
                    _date == null
                        ? (itinerary
                              ? 'Choose trip start date'
                              : 'Choose visit date')
                        : _dateText(_date!),
                  ),
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: _party,
                  enabled: !_submitting,
                  decoration: const InputDecoration(labelText: 'Party size'),
                  keyboardType: TextInputType.number,
                  validator: (value) {
                    final size = int.tryParse(value ?? '');
                    return size == null || size < 1 || size > 1000
                        ? 'Enter a whole number from 1 to 1000.'
                        : null;
                  },
                ),
                const SizedBox(height: 16),
                if (_reviewed) ...[
                  Text(
                    'Add a hotel (optional)',
                    style: Theme.of(context).textTheme.titleLarge,
                  ),
                  _hotelOptions(),
                  const SizedBox(height: 12),
                ],
                if (_error case final error?)
                  Text(
                    error,
                    style: TextStyle(
                      color: Theme.of(context).colorScheme.error,
                    ),
                  ),
                if (_reviewed) ...[
                  FilledButton(
                    onPressed: _submitting || _hotel == null
                        ? null
                        : () => _submit(hotelId: _hotel!.id),
                    child: const Text('Review charges with hotel'),
                  ),
                  OutlinedButton(
                    onPressed: _submitting ? null : _submit,
                    child: const Text('Review charges without hotel'),
                  ),
                  if (_submitting) const LinearProgressIndicator(),
                ] else
                  FilledButton(
                    onPressed: _submitting
                        ? null
                        : (itinerary ? _review : _submit),
                    child: Text(
                      _submitting
                          ? 'Loading charges…'
                          : (itinerary
                                ? 'Confirm itinerary'
                                : 'Review charges'),
                    ),
                  ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}
