import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../../core/theme/explore_lanka_theme.dart';
import '../../attractions/data/attraction.dart';
import '../data/travel_day.dart';
import '../data/trip_planning_repository.dart';

class DayRouteMapScreen extends StatefulWidget {
  const DayRouteMapScreen({
    super.key,
    required this.day,
    required this.stops,
    required this.repository,
    required this.transport,
    required this.onOpen,
  });

  final TravelDay day;
  final List<Attraction> stops;
  final TripPlanningRepository repository;
  final String transport;
  final ValueChanged<Attraction> onOpen;

  @override
  State<DayRouteMapScreen> createState() => _DayRouteMapScreenState();
}

class _DayRouteMapScreenState extends State<DayRouteMapScreen> {
  final _transform = TransformationController();
  bool _expanded = false;
  bool _loading = false;
  bool _failed = false;
  RoadRoute? _route;

  bool get _canRoute =>
      widget.stops.length > 1 && widget.stops.length == widget.day.stops.length;

  @override
  void initState() {
    super.initState();
    if (_canRoute) _loadRoute();
  }

  Future<void> _loadRoute() async {
    setState(() {
      _loading = true;
      _failed = false;
    });
    try {
      final route = await widget.repository.roadRoute(
        widget.stops.map((stop) => stop.id).toList(),
        widget.transport,
      );
      if (!mounted) return;
      _transform.value = Matrix4.identity();
      setState(() {
        _route = route;
        _loading = false;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _loading = false;
        _failed = true;
      });
    }
  }

  Future<void> _openDirections(List<Attraction> stops) async {
    String coordinates(Attraction stop) => '${stop.latitude},${stop.longitude}';
    final mode = switch (widget.transport) {
      'Walking' => 'walking',
      'Public Transport' => 'transit',
      _ => 'driving',
    };
    final uri = Uri.https('www.google.com', '/maps/dir/', {
      'api': '1',
      'origin': coordinates(stops.first),
      'destination': coordinates(stops.last),
      'travelmode': mode,
      if (stops.length > 2)
        'waypoints': stops
            .skip(1)
            .take(stops.length - 2)
            .map(coordinates)
            .join('|'),
    });
    try {
      if (await launchUrl(uri, mode: LaunchMode.externalApplication)) return;
    } catch (_) {
      // A device without a URL handler can still use the in-app preview.
    }
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(content: Text('Could not open Google Maps.')),
    );
  }

  @override
  void dispose() {
    _transform.dispose();
    super.dispose();
  }

  void _toggleExpanded() {
    _transform.value = Matrix4.identity();
    setState(() => _expanded = !_expanded);
  }

  @override
  Widget build(BuildContext context) {
    final stops = widget.stops;
    final route = _route;
    final distance = route?.distanceKm ?? _routeDistance(stops);
    final completeRoute = _canRoute && stops.length <= 5;
    final status = switch ((_loading, _failed, route)) {
      (true, _, _) => 'Finding the route…',
      (_, true, _) => 'Road routing is temporarily unavailable.',
      (_, _, final RoadRoute route) =>
        '${route.estimate ? 'Driving estimate for public transport' : 'Estimated travel time'}: ${_formatDuration(route.durationMinutes)}',
      _ when stops.length < widget.day.stops.length =>
        'Some stops have no map coordinates. Showing available locations.',
      _ when _canRoute =>
        'No connected route was found for this transport option.',
      _ => 'One mapped stop on this day.',
    };
    final map = DecoratedBox(
      position: DecorationPosition.foreground,
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: const Color(0xFF38465A)),
      ),
      child: ClipRRect(
        borderRadius: BorderRadius.circular(20),
        child: Stack(
          fit: StackFit.expand,
          children: [
            InteractiveViewer(
              transformationController: _transform,
              maxScale: 5,
              boundaryMargin: const EdgeInsets.all(48),
              child: CustomPaint(
                painter: _RoutePainter(stops, widget.day.stops, route),
              ),
            ),
            Positioned(
              top: 12,
              left: 12,
              child: Chip(
                avatar: const Icon(Icons.route_outlined, size: 17),
                label: Text(
                  !_canRoute
                      ? '${stops.length} mapped'
                      : '${distance.toStringAsFixed(1)} km ${route == null ? 'direct' : 'along route'}',
                ),
                backgroundColor: const Color(0xFF262C36),
                side: const BorderSide(color: Color(0xFF465263)),
                shape: const StadiumBorder(),
              ),
            ),
            Positioned(
              top: 12,
              right: 12,
              child: IconButton.filledTonal(
                tooltip: _expanded ? 'Exit expanded map' : 'Expand map',
                onPressed: _toggleExpanded,
                icon: Icon(
                  _expanded ? Icons.fullscreen_exit : Icons.fullscreen,
                ),
              ),
            ),
            if (route != null)
              const Positioned(
                bottom: 12,
                left: 12,
                child: Text(
                  '© OpenStreetMap contributors',
                  style: TextStyle(color: Colors.white70, fontSize: 10),
                ),
              ),
            Positioned(
              bottom: 12,
              right: 12,
              child: IconButton.filledTonal(
                tooltip: 'Reset map view',
                onPressed: () => _transform.value = Matrix4.identity(),
                icon: const Icon(Icons.center_focus_strong),
              ),
            ),
          ],
        ),
      ),
    );
    return Theme(
      data: buildTripPlanningTheme(),
      child: Scaffold(
        appBar: AppBar(
          actions: [
            if (_expanded && completeRoute)
              IconButton(
                tooltip: 'Directions in Google Maps',
                onPressed: () => _openDirections(stops),
                icon: const Icon(Icons.directions_outlined),
              ),
          ],
          title: Text(
            'Day ${widget.day.number} — Route Preview',
            style: const TextStyle(fontWeight: FontWeight.w700),
          ),
        ),
        body: _expanded
            ? Padding(
                padding: const EdgeInsets.fromLTRB(12, 8, 12, 16),
                child: map,
              )
            : Center(
                child: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 960),
                  child: ListView(
                    padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
                    children: [
                      AspectRatio(aspectRatio: 4 / 3, child: map),
                      const SizedBox(height: 14),
                      Text(status),
                      if (_failed)
                        Align(
                          alignment: Alignment.centerLeft,
                          child: TextButton(
                            onPressed: _loadRoute,
                            child: const Text('Retry road route'),
                          ),
                        ),
                      if (completeRoute)
                        OutlinedButton.icon(
                          onPressed: () => _openDirections(stops),
                          icon: const Icon(Icons.directions_outlined),
                          label: const Text('Directions in Google Maps'),
                        ),
                      const SizedBox(height: 20),
                      const Text(
                        'Stops in order',
                        style: TextStyle(
                          fontSize: 18,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                      for (final (index, stop) in widget.day.stops.indexed)
                        ListTile(
                          contentPadding: EdgeInsets.zero,
                          leading: CircleAvatar(child: Text('${index + 1}')),
                          title: Text(stop.name),
                          subtitle: stop.displayLocation.isEmpty
                              ? null
                              : Text(stop.displayLocation),
                          trailing:
                              !completeRoute &&
                                  index > 0 &&
                                  stops.contains(stop) &&
                                  stops.contains(widget.day.stops[index - 1])
                              ? IconButton(
                                  tooltip: 'Directions to ${stop.name}',
                                  icon: const Icon(Icons.directions_outlined),
                                  onPressed: () => _openDirections([
                                    widget.day.stops[index - 1],
                                    stop,
                                  ]),
                                )
                              : const Icon(Icons.chevron_right),
                          onTap: () => widget.onOpen(stop),
                        ),
                    ],
                  ),
                ),
              ),
      ),
    );
  }
}

String _formatDuration(double minutes) {
  final total = minutes.round();
  if (total == 0) return '<1 min';
  if (total < 60) return '$total min';
  final hours = total ~/ 60;
  final remaining = total % 60;
  return remaining == 0 ? '$hours hr' : '$hours hr $remaining min';
}

double _routeDistance(List<Attraction> stops) {
  const radians = math.pi / 180;
  var total = 0.0;
  for (var i = 1; i < stops.length; i++) {
    final start = stops[i - 1];
    final end = stops[i];
    final lat = (end.latitude - start.latitude) * radians;
    final lon = (end.longitude - start.longitude) * radians;
    final a =
        math.pow(math.sin(lat / 2), 2) +
        math.cos(start.latitude * radians) *
            math.cos(end.latitude * radians) *
            math.pow(math.sin(lon / 2), 2);
    total += 2 * 6371 * math.asin(math.sqrt(a.clamp(0, 1)));
  }
  return total;
}

class _RoutePainter extends CustomPainter {
  const _RoutePainter(this.stops, this.dayStops, this.route);

  final List<Attraction> dayStops;

  final RoadRoute? route;

  final List<Attraction> stops;

  @override
  void paint(Canvas canvas, Size size) {
    if (size.width <= 16 || size.height <= 16) return;
    canvas.drawColor(const Color(0xFF172438), BlendMode.src);
    final grid = Paint()..color = const Color(0xFF26364B);
    for (double x = 24; x < size.width; x += 36) {
      canvas.drawLine(Offset(x, 0), Offset(x, size.height), grid);
    }
    for (double y = 24; y < size.height; y += 36) {
      canvas.drawLine(Offset(0, y), Offset(size.width, y), grid);
    }
    final origin = stops.first;
    final correction = math.cos(origin.latitude * math.pi / 180);
    Offset project(double longitude, double latitude) => Offset(
      (longitude - origin.longitude) * correction,
      origin.latitude - latitude,
    );
    final points = [
      for (final stop in stops) project(stop.longitude, stop.latitude),
    ];
    final road = route?.coordinates;
    final linePoints = road == null
        ? points
        : [for (final point in road) project(point.longitude, point.latitude)];
    var minX = points.first.dx;
    var maxX = minX;
    var minY = points.first.dy;
    var maxY = minY;
    for (final point in [...points, ...linePoints]) {
      minX = math.min(minX, point.dx);
      maxX = math.max(maxX, point.dx);
      minY = math.min(minY, point.dy);
      maxY = math.max(maxY, point.dy);
    }
    final center = Offset((minX + maxX) / 2, (minY + maxY) / 2);
    final scale = math.min(
      math.max(1, size.width - 76) / math.max(maxX - minX, 0.001),
      math.max(1, size.height - 166) / math.max(maxY - minY, 0.001),
    );
    Offset fit(Offset point) =>
        size.center(Offset.zero) + (point - center) * scale;
    final line = Paint()
      ..color = route == null
          ? const Color(0xFF8695A9)
          : const Color(0xFF66DAC4)
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round
      ..style = PaintingStyle.stroke
      ..strokeWidth = route == null ? 2 : 4;
    final start = fit(linePoints.first);
    final path = Path()..moveTo(start.dx, start.dy);
    for (final point in linePoints.skip(1)) {
      final pixel = fit(point);
      path.lineTo(pixel.dx, pixel.dy);
    }
    if (route != null || stops.length == dayStops.length) {
      canvas.drawPath(path, line);
    }
    for (final (index, point) in points.indexed) {
      final marker = fit(point);
      canvas.drawCircle(marker, 15, Paint()..color = const Color(0xFF657388));
      canvas.drawCircle(marker, 14, Paint()..color = const Color(0xFF273140));
      final label = TextPainter(
        text: TextSpan(
          text: '${dayStops.indexOf(stops[index]) + 1}',
          style: const TextStyle(
            color: Color(0xFFF3F5F8),
            fontWeight: FontWeight.bold,
          ),
        ),
        textDirection: TextDirection.ltr,
      )..layout();
      label.paint(canvas, marker - Offset(label.width / 2, label.height / 2));
      label.dispose();

      final name = TextPainter(
        text: TextSpan(
          text: stops[index].name,
          style: const TextStyle(
            color: Colors.white,
            fontSize: 12,
            fontWeight: FontWeight.w600,
          ),
        ),
        maxLines: 1,
        ellipsis: '…',
        textDirection: TextDirection.ltr,
      )..layout(maxWidth: math.min(168, size.width - 16));
      final left = (marker.dx - name.width / 2)
          .clamp(8, size.width - name.width - 8)
          .toDouble();
      final top = marker.dy + 19;
      canvas.drawRRect(
        RRect.fromRectAndRadius(
          Rect.fromLTWH(left - 4, top - 2, name.width + 8, name.height + 4),
          const Radius.circular(4),
        ),
        Paint()..color = const Color(0xEE111B2A),
      );
      name.paint(canvas, Offset(left, top));
      name.dispose();
    }
  }

  @override
  bool shouldRepaint(_RoutePainter oldDelegate) =>
      oldDelegate.stops != stops ||
      oldDelegate.dayStops != dayStops ||
      oldDelegate.route != route;
}
