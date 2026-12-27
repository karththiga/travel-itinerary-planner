import 'package:flutter/material.dart';

import '../data/trip_planning_repository.dart';

/// The thumbs-down actions: one per reason the traveller can give (REC-04).
const dislikeReasons = {
  RecommendationAction.dislike,
  RecommendationAction.visited,
  RecommendationAction.similar,
};

/// Asks why a suggestion is not for the traveller. Only "Not interested" is a
/// not-relevant label; "Already visited" and "Too similar" are kept out of
/// relevance training. Returns null when the sheet is dismissed.
Future<RecommendationAction?> showDislikeReasonSheet(BuildContext context) {
  return showModalBottomSheet<RecommendationAction>(
    context: context,
    showDragHandle: true,
    builder: (context) => SafeArea(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(24, 0, 24, 8),
            child: Text(
              'Why is this not for you?',
              style: Theme.of(context).textTheme.titleMedium,
            ),
          ),
          for (final (action, icon, label) in const [
            (
              RecommendationAction.dislike,
              Icons.sentiment_dissatisfied_outlined,
              'Not interested',
            ),
            (
              RecommendationAction.visited,
              Icons.where_to_vote_outlined,
              'Already visited',
            ),
            (
              RecommendationAction.similar,
              Icons.content_copy_outlined,
              'Too similar to other suggestions',
            ),
          ])
            ListTile(
              leading: Icon(icon),
              title: Text(label),
              onTap: () => Navigator.of(context).pop(action),
            ),
          const SizedBox(height: 8),
        ],
      ),
    ),
  );
}
