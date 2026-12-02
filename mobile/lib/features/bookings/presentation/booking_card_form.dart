import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../data/booking_repository.dart';

class BookingCardForm extends StatefulWidget {
  const BookingCardForm({super.key, required this.card});

  final BookingCard card;

  @override
  State<BookingCardForm> createState() => _BookingCardFormState();
}

class _BookingCardFormState extends State<BookingCardForm> {
  final _form = GlobalKey<FormState>();

  String get _testNumber => switch (widget.card) {
    BookingCard.visa => '4111 1111 1111 1111',
    BookingCard.mastercard => '5555 5555 5555 4444',
  };

  String? _validateExpiry(String? value) {
    final match = RegExp(r'^(0[1-9]|1[0-2])/([0-9]{2})$')
        .firstMatch(value ?? '');
    if (match == null) return 'Enter a valid expiry in MM/YY format.';
    final month = int.parse(match[1]!);
    final year = 2000 + int.parse(match[2]!);
    final now = DateTime.now();
    if (year < now.year || (year == now.year && month < now.month)) {
      return 'This card has expired.';
    }
    return null;
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: Text('${widget.card.label} card payment'),
    scrollable: true,
    content: Form(
      key: _form,
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Test cards only. Use $_testNumber.'),
          TextFormField(
            decoration: const InputDecoration(labelText: 'Cardholder name'),
            textCapitalization: TextCapitalization.words,
            maxLength: 80,
            validator: (value) =>
                (value ?? '').trim().runes.length < 2 ||
                    !RegExp(r'\p{L}', unicode: true).hasMatch(value ?? '')
                ? 'Enter the cardholder name.'
                : null,
          ),
          TextFormField(
            decoration: const InputDecoration(labelText: 'Card number'),
            keyboardType: TextInputType.number,
            inputFormatters: [
              FilteringTextInputFormatter.allow(RegExp(r'[0-9 ]')),
              LengthLimitingTextInputFormatter(19),
            ],
            validator: (value) {
              final digits = (value ?? '').replaceAll(' ', '');
              if (digits.length != 16) return 'Enter a 16-digit card number.';
              if (digits != _testNumber.replaceAll(' ', '')) {
                return 'Use the test number shown for this card type.';
              }
              return null;
            },
          ),
          TextFormField(
            decoration: const InputDecoration(
              labelText: 'Expiry date',
              hintText: 'MM/YY',
            ),
            keyboardType: TextInputType.datetime,
            inputFormatters: [
              FilteringTextInputFormatter.allow(RegExp(r'[0-9/]')),
              LengthLimitingTextInputFormatter(5),
            ],
            validator: _validateExpiry,
          ),
          TextFormField(
            decoration: const InputDecoration(labelText: 'Security code (CVV)'),
            obscureText: true,
            keyboardType: TextInputType.number,
            inputFormatters: [
              FilteringTextInputFormatter.digitsOnly,
              LengthLimitingTextInputFormatter(3),
            ],
            validator: (value) => (value ?? '').length == 3
                ? null
                : 'Enter a 3-digit security code.',
          ),
        ],
      ),
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context, false),
        child: const Text('Cancel'),
      ),
      FilledButton(
        onPressed: () {
          if (_form.currentState!.validate()) Navigator.pop(context, true);
        },
        child: const Text('Confirm payment'),
      ),
    ],
  );
}
