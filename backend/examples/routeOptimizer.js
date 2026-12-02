const { optimizeVisitOrder } = require('../services/routeOptimizer');

// Edit these values to test a different route.
// Both the rows and columns use the order in stopNames.
const stopNames = ['A', 'B', 'C'];
// const travelTimesMinutes = [
//   [0, 20, 30], // From A
//   [20, 0, 60], // From B
//   [30, 60, 0], // From C
// ];
const travelTimesMinutes = [
  [0, 16, 33], // From A
  [16, 0, 18], // From B
  [36, 18, 0], // From C
];
const startIndex = 0; // A

const { order, totalMinutes } = optimizeVisitOrder(travelTimesMinutes, startIndex);
console.log(order.map(index => stopNames[index]).join(' → '));
console.log(`Total travel time: ${totalMinutes} minutes`);
