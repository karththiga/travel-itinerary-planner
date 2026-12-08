const path = require('node:path');
const express = require('express');
const cors = require('cors');
const api = require('./routes');

const app = express();

app.use(cors());
app.use(express.json());

app.get('/', (req, res) => {
  res.json({ message: 'Travel Itinerary Planner API is running' });
});
app.use('/api', api);
// Attraction photos (public/images/attractions); credits are on each attraction's `photo`.
app.use('/images', express.static(path.join(__dirname, 'public', 'images'), { maxAge: '7d', index: false }));

module.exports = app;
