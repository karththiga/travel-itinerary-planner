import 'package:flutter/material.dart';

class BookingItinerary extends StatelessWidget {
  const BookingItinerary({
    super.key,
    required this.tripDays,
    required this.dayStops,
  });

  final int tripDays;
  final Map<int, List<String>> dayStops;

  @override
  Widget build(BuildContext context) {
    final style = Theme.of(context).textTheme.titleSmall;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        for (var day = 1; day <= tripDays; day++)
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 4),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('Day $day', style: style),
                for (final stop in dayStops[day] ?? const ['Free day'])
                  Text(stop),
              ],
            ),
          ),
      ],
    );
  }
}
