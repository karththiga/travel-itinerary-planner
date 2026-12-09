import 'package:flutter/material.dart';

import '../../../core/theme/explore_lanka_theme.dart';
import '../data/itinerary.dart';

/// Shows what disrupted the trip and the repaired plan's changes (ADAPT-01). Pops with true when
/// the traveller applies the changes.
class PlanChangeSheet extends StatelessWidget {
  const PlanChangeSheet({super.key, required this.check});

  final TripCheck check;

  static IconData _icon(String type) => switch (type) {
    'rain' => Icons.umbrella_outlined,
    'closed' => Icons.block,
    'behind' => Icons.schedule,
    'moved' => Icons.east,
    'retimed' => Icons.update,
    'dropped' => Icons.remove_circle_outline,
    'added' => Icons.add_circle_outline,
    _ => Icons.info_outline,
  };

  static String describe(PlanChange change) {
    final from = change.fromStart == null
        ? ''
        : 'Day ${change.fromDay} ${clockLabel(change.fromStart!)}';
    final to = change.toStart == null
        ? ''
        : 'Day ${change.toDay} ${clockLabel(change.toStart!)}';
    return switch (change.type) {
      'moved' => '${change.name}: $from → $to',
      'retimed' =>
        '${change.name}: ${clockLabel(change.fromStart!)} → ${clockLabel(change.toStart!)}',
      'dropped' => '${change.name}: removed from Day ${change.fromDay}',
      'added' => '${change.name}: added on $to',
      _ => change.name,
    };
  }

  @override
  Widget build(BuildContext context) {
    final proposal = check.proposal!;
    final theme = Theme.of(context);
    return SafeArea(
      child: ConstrainedBox(
        constraints: BoxConstraints(
          maxHeight: MediaQuery.sizeOf(context).height * 0.8,
        ),
        child: ListView(
          shrinkWrap: true,
          padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
          children: [
            Text(
              'Plan changed',
              style: theme.textTheme.titleLarge?.copyWith(
                fontWeight: FontWeight.w700,
              ),
            ),
            const SizedBox(height: 12),
            for (final disruption in check.disruptions)
              ListTile(
                dense: true,
                contentPadding: EdgeInsets.zero,
                leading: Icon(_icon(disruption.type), color: exploreOrange),
                title: Text(disruption.message),
              ),
            const Divider(height: 24),
            Text(
              proposal.changes.isEmpty
                  ? 'No change is possible for the rest of the trip.'
                  : 'Suggested changes',
              style: theme.textTheme.titleMedium?.copyWith(
                fontWeight: FontWeight.w700,
              ),
            ),
            for (final change in proposal.changes)
              ListTile(
                dense: true,
                contentPadding: EdgeInsets.zero,
                leading: Icon(_icon(change.type)),
                title: Text(describe(change)),
              ),
            const SizedBox(height: 4),
            Text(
              proposal.optimized
                  ? 'Optimised to keep the rest of your plan as it was.'
                  : 'Quick fix: the full optimiser was unavailable.',
              style: TextStyle(color: theme.colorScheme.onSurfaceVariant),
            ),
            const SizedBox(height: 16),
            FilledButton(
              onPressed: proposal.changes.isEmpty
                  ? null
                  : () => Navigator.of(context).pop(true),
              style: FilledButton.styleFrom(
                minimumSize: const Size.fromHeight(50),
              ),
              child: const Text('Apply changes'),
            ),
            const SizedBox(height: 8),
            OutlinedButton(
              onPressed: () => Navigator.of(context).pop(false),
              style: OutlinedButton.styleFrom(
                minimumSize: const Size.fromHeight(50),
              ),
              child: const Text('Keep current plan'),
            ),
          ],
        ),
      ),
    );
  }
}
