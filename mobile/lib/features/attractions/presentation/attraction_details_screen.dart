import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../bookings/data/booking_repository.dart';
import '../../bookings/presentation/booking_scope.dart';
import '../../bookings/presentation/booking_screen.dart';

import '../data/attraction.dart';
import '../data/attraction_editorial.dart';
import 'attraction_card.dart';

class AttractionDetailsScreen extends StatefulWidget {
  const AttractionDetailsScreen({
    super.key,
    required this.place,
    required this.saved,
    required this.onToggleSaved,
  });

  final Attraction place;
  final bool saved;
  final Future<void> Function() onToggleSaved;

  @override
  State<AttractionDetailsScreen> createState() =>
      _AttractionDetailsScreenState();
}

class _AttractionDetailsScreenState extends State<AttractionDetailsScreen> {
  bool _updating = false;

  Future<void> _toggleSaved() async {
    setState(() => _updating = true);
    try {
      await widget.onToggleSaved();
    } finally {
      if (mounted) setState(() => _updating = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final place = widget.place;
    final bookings = BookingScope.maybeOf(context);
    final theme = Theme.of(context);
    final editorial = AttractionEditorial.forPlace(place);
    final photo = place.photo;
    final opening = place.openingTime.trim();
    final closing = place.closingTime.trim();
    final hours = [
      if (opening.isNotEmpty) 'Opens $opening',
      if (closing.isNotEmpty) 'Closes $closing',
    ].join(' · ');

    return Scaffold(
      appBar: AppBar(
        title: const Text('Attraction details'),
        actions: [
          if (bookings != null && RegExp(r'^[a-f0-9]{24}$').hasMatch(place.id))
            TextButton(
              onPressed: () => Navigator.of(context).push(
                MaterialPageRoute<void>(
                  builder: (_) => BookingScreen(
                    repository: bookings,
                    selection: BookingSelection([place.id]),
                    title: place.name,
                  ),
                ),
              ),
              child: const Text('Book attraction'),
            ),
        ],
      ),
      bottomNavigationBar: SafeArea(
        top: false,
        minimum: const EdgeInsets.fromLTRB(16, 8, 16, 12),
        child: Center(
          heightFactor: 1,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 688),
            child: SizedBox(
              width: double.infinity,
              child: FilledButton.icon(
                icon: Icon(
                  widget.saved ? Icons.bookmark : Icons.bookmark_border,
                ),
                label: Text(
                  widget.saved ? 'Remove from Saved' : 'Save Attraction',
                ),
                onPressed: _updating ? null : _toggleSaved,
              ),
            ),
          ),
        ),
      ),
      body: SafeArea(
        top: false,
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 720),
            child: ListView(
              padding: const EdgeInsets.all(16),
              children: [
                SizedBox(
                  height: 222,
                  child: Stack(
                    fit: StackFit.expand,
                    children: [
                      AttractionPhoto(place: place),
                      if (photo != null)
                        Positioned(
                          top: 8,
                          right: 8,
                          child: IconButton.filled(
                            tooltip: 'Photo credits',
                            icon: const Icon(Icons.info_outline),
                            onPressed: () => showDialog<void>(
                              context: context,
                              builder: (context) => AlertDialog(
                                title: const Text('Photo credits'),
                                content: _PhotoCredit(photo: photo),
                                actions: [
                                  TextButton(
                                    onPressed: () =>
                                        Navigator.of(context).pop(),
                                    child: const Text('Close'),
                                  ),
                                ],
                              ),
                            ),
                          ),
                        ),
                    ],
                  ),
                ),
                if (photo == null && editorial != null)
                  Padding(
                    padding: const EdgeInsets.only(top: 5),
                    child: Text(
                      'Destination illustration',
                      style: theme.textTheme.bodySmall,
                    ),
                  ),
                const SizedBox(height: 18),
                Text(
                  place.name,
                  style: theme.textTheme.headlineMedium?.copyWith(
                    fontWeight: FontWeight.w900,
                  ),
                ),
                if (place.description.trim().isNotEmpty) ...[
                  const SizedBox(height: 8),
                  Text(place.description),
                  if (place.descriptionSource case final source?) ...[
                    const SizedBox(height: 6),
                    _DescriptionCredit(source: source),
                  ],
                ],
                const SizedBox(height: 16),
                Card(
                  color: Colors.white,
                  elevation: 0,
                  child: Column(
                    children: [
                      _Detail(
                        icon: Icons.place_outlined,
                        title: 'Location',
                        value: place.displayLocation,
                      ),
                      _Detail(
                        icon: Icons.category_outlined,
                        title: 'Category',
                        value: place.category,
                      ),
                      _Detail(
                        icon: Icons.schedule,
                        title:
                            place.visitDuration == null &&
                                editorial?.suggestedVisit != null
                            ? 'Suggested visit'
                            : 'Estimated visit',
                        value:
                            place.visitDuration ??
                            editorial?.suggestedVisit ??
                            '',
                      ),
                      _Detail(
                        icon: Icons.access_time,
                        title: 'Opening hours',
                        value: hours.isNotEmpty
                            ? hours
                            : editorial?.hours ?? '',
                      ),
                      _Detail(
                        icon: Icons.payments_outlined,
                        title: 'Indicative entry cost',
                        value: place.admissionLabel,
                      ),
                      if (editorial?.visitorNote case final note?)
                        _Detail(
                          icon: Icons.info_outline,
                          title: 'Before you go',
                          value: note,
                        ),
                    ],
                  ),
                ),
                if (place.coordinateSource case final source?) ...[
                  const SizedBox(height: 8),
                  Wrap(
                    spacing: 8,
                    runSpacing: 4,
                    children: [
                      _creditLink(context, source.credit, source.url),
                      _creditLink(context, source.license, source.licenseUrl),
                    ],
                  ),
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _Detail extends StatelessWidget {
  const _Detail({required this.icon, required this.title, required this.value});

  final IconData icon;
  final String title;
  final String value;

  @override
  Widget build(BuildContext context) {
    return ListTile(
      leading: Icon(icon, color: Theme.of(context).colorScheme.secondary),
      title: Text(title),
      subtitle: Text(value.trim().isEmpty ? 'Not listed' : value),
    );
  }
}

Widget _creditLink(BuildContext context, String label, String? url) {
  final style = Theme.of(context).textTheme.bodySmall;
  final uri = url == null ? null : Uri.tryParse(url);
  if (uri == null || !uri.isScheme('https') || uri.host.isEmpty) {
    return Text(label, style: style);
  }
  return Semantics(
    link: true,
    child: InkWell(
      onTap: () => launchUrl(uri, mode: LaunchMode.externalApplication),
      child: Text(
        label,
        style: style?.copyWith(decoration: TextDecoration.underline),
      ),
    ),
  );
}

/// Credit for a description excerpted from Wikipedia (CC BY-SA).
class _DescriptionCredit extends StatelessWidget {
  const _DescriptionCredit({required this.source});

  final DescriptionSourceInfo source;

  @override
  Widget build(BuildContext context) {
    return Wrap(
      spacing: 8,
      runSpacing: 4,
      children: [
        _creditLink(
          context,
          'From ${source.name}: ${source.title}',
          source.url,
        ),
        _creditLink(context, source.license, source.licenseUrl),
        Text('Excerpt', style: Theme.of(context).textTheme.bodySmall),
      ],
    );
  }
}

class _PhotoCredit extends StatelessWidget {
  const _PhotoCredit({required this.photo});

  final AttractionPhotoInfo photo;

  @override
  Widget build(BuildContext context) {
    return Wrap(
      spacing: 8,
      runSpacing: 4,
      children: [
        _creditLink(context, 'Photo by ${photo.author}', photo.sourceUrl),
        _creditLink(context, photo.license, photo.licenseUrl),
        Text(
          'Resized for display',
          style: Theme.of(context).textTheme.bodySmall,
        ),
      ],
    );
  }
}
