import 'package:flutter/material.dart';

import '../data/assistant_repository.dart';

/// Shows why a place was suggested (ASSIST-01), loading the explanation when the sheet opens.
Future<void> showExplanationSheet(
  BuildContext context, {
  required String name,
  required Future<Explanation> Function() load,
}) {
  return showModalBottomSheet<void>(
    context: context,
    showDragHandle: true,
    isScrollControlled: true,
    builder: (context) => _ExplanationSheet(name: name, load: load),
  );
}

class _ExplanationSheet extends StatefulWidget {
  const _ExplanationSheet({required this.name, required this.load});

  final String name;
  final Future<Explanation> Function() load;

  @override
  State<_ExplanationSheet> createState() => _ExplanationSheetState();
}

class _ExplanationSheetState extends State<_ExplanationSheet> {
  late Future<Explanation> _explanation = widget.load();

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final muted = TextStyle(
      color: theme.colorScheme.onSurfaceVariant,
      fontSize: 12,
    );
    return SafeArea(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'Why ${widget.name}?',
              style: theme.textTheme.titleLarge?.copyWith(
                fontWeight: FontWeight.w700,
              ),
            ),
            const SizedBox(height: 12),
            FutureBuilder(
              future: _explanation,
              builder: (context, snapshot) {
                if (snapshot.connectionState != ConnectionState.done) {
                  return const Padding(
                    padding: EdgeInsets.symmetric(vertical: 16),
                    child: Row(
                      children: [
                        SizedBox.square(
                          dimension: 18,
                          child: CircularProgressIndicator(strokeWidth: 2),
                        ),
                        SizedBox(width: 12),
                        Text('Writing an explanation…'),
                      ],
                    ),
                  );
                }
                if (snapshot.error case final error?) {
                  return Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        error is AssistantException
                            ? error.message
                            : 'Could not explain this suggestion.',
                      ),
                      TextButton(
                        onPressed: () =>
                            setState(() => _explanation = widget.load()),
                        child: const Text('Retry'),
                      ),
                    ],
                  );
                }
                final explanation = snapshot.data!;
                return Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(explanation.text, style: theme.textTheme.bodyLarge),
                    const SizedBox(height: 12),
                    Text(
                      explanation.generated
                          ? 'Written by AI from the reasons this place was suggested.'
                          : 'Based on the reasons this place was suggested.',
                      style: muted,
                    ),
                  ],
                );
              },
            ),
          ],
        ),
      ),
    );
  }
}
