# Local OSRM road network

The backend reads road travel times from OSRM servers built from the Sri Lanka OpenStreetMap extract (Geofabrik). Docker must be running.

```sh
cd backend/osrm
./prepare.sh              # downloads the extract and builds car and foot networks (a few minutes)
docker compose up -d      # car on :5002, foot on :5001
```

Then add the servers to `backend/.env`:

```
OSRM_URL=http://localhost:5002
OSRM_FOOT_URL=http://localhost:5001
# Optional
OSRM_MAX_TABLE_SIZE=100
OSRM_TIMEOUT_MS=15000
```

`OSRM_MAX_TABLE_SIZE` must not exceed the server's `--max-table-size` (200 here). Larger catalogs are requested in blocks.

The car server uses host port 5002 because macOS AirPlay Receiver already listens on 5000. To use other host ports, set `OSRM_CAR_PORT` or `OSRM_FOOT_PORT` when running `docker compose up -d` and update the URLs in `backend/.env` to match.

Check a server:

```sh
curl 'http://localhost:5002/table/v1/driving/79.8612,6.9271;80.6337,7.2906?annotations=duration,distance'
```

To refresh the map data, run `FORCE=1 ./prepare.sh` and restart the containers.

To export the matrix of all active attractions for offline solvers:

```sh
cd backend
npm run travel-times:export -- --transport Car       # writes data/travel-times/car.json
```

OpenStreetMap data © OpenStreetMap contributors, available under the Open Database License.
