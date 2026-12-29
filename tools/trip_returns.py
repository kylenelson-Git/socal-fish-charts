"""W41 return regression. Invented offshore stops and five public harbors.
Only the inputs come from the 30-trip exercise. Recalculate runs without Leaflet
and use real elapsed minutes across the Pacific daylight-saving change.
"""
import datetime as dt
import math
from zoneinfo import ZoneInfo

PACIFIC = ZoneInfo("America/Los_Angeles")
PORTS = [
    (33.4578, -117.6925),  # Dana Point Harbor
    (33.206, -117.4045),  # Oceanside Harbor
    (32.759, -117.2563),  # Mission Bay
    (32.62167, -117.245),  # Point Loma
    (33.5935, -117.8815),  # Newport Beach
]
# Trip, port, date, knots, start now (None = plan the day before), typed return, choices.
TRIPS = [
    ('T01', 0, '2027-01-12', 8, '06:00', '12:00', [(33.425388, -117.725082)]),
    ('T02', 0, '2027-02-15', 12, None, '15:00', [(33.317728, -117.872087), (32.90576, -118.152194)]),
    ('T03', 0, '2027-03-13', 14, '13:00', '03:30', [(33.26547, -118.258023)]),
    ('T04', 0, '2027-03-14', 10, None, '16:30', [(33.190797, -118.474923)]),
    ('T05', 0, '2027-01-20', 12, '15:30', '', [(33.181884, -118.144904)]),
    ('T06', 0, '2027-06-21', 8, None, '', [(32.934641, -119.137453)]),
    ('T07', 1, '2027-01-12', 12, '06:00', '12:00', [(33.158401, -117.452201)]),
    ('T08', 1, '2027-02-15', 14, None, '15:00', [(33.051362, -117.602144), (32.599221, -117.907971)]),
    ('T09', 1, '2027-03-13', 17, '13:00', '03:30', [(32.983558, -118.055842)]),
    ('T10', 1, '2027-03-14', 12, None, '16:30', [(32.901487, -118.292876)]),
    ('T11', 1, '2027-01-20', 16, '16:00', '', [(32.864067, -117.962756)]),
    ('T12', 1, '2027-06-21', 12, None, '', [(32.889082, -118.876803)]),
    ('T13', 2, '2027-01-12', 18, '06:00', '12:00', [(32.74522, -117.270047)]),
    ('T14', 2, '2027-02-15', 20, None, '15:00', [(32.589795, -117.471425), (32.097478, -117.802092)]),
    ('T15', 2, '2027-03-13', 21, '13:00', '03:30', [(32.50641, -117.991327)]),
    ('T16', 2, '2027-03-14', 15, None, '16:30', [(32.410542, -118.266028)]),
    ('T17', 2, '2027-01-20', 18, '15:00', '', [(32.269952, -118.048315)]),
    ('T18', 2, '2027-06-21', 20, None, '', [(32.749329, -118.816853)]),
    ('T19', 3, '2027-01-12', 25, '06:00', '12:00', [(32.567306, -117.299116)]),
    ('T20', 3, '2027-02-15', 22, None, '15:00', [(32.437893, -117.478236), (31.90538, -117.83466)]),
    ('T21', 3, '2027-03-13', 27, '13:00', '03:30', [(32.338858, -118.065665)]),
    ('T22', 3, '2027-03-14', 16, None, '16:30', [(32.216306, -118.41502)]),
    ('T23', 3, '2027-01-20', 20, '16:30', '', [(32.324606, -117.727353)]),
    ('T24', 3, '2027-06-21', 35, None, '', [(32.567992, -118.759959)]),
    ('T25', 4, '2027-01-12', 35, '06:00', '12:00', [(33.566193, -117.908996)]),
    ('T26', 4, '2027-02-15', 28, None, '15:00', [(33.395139, -118.135947), (32.822359, -118.52264)]),
    ('T27', 4, '2027-03-13', 35, '13:00', '03:30', [(33.280272, -118.798834)]),
    ('T28', 4, '2027-03-14', 20, None, '16:30', [(33.1346, -119.216682)]),
    ('T29', 4, '2027-01-20', 35, '16:00', '', [(33.018227, -118.819977)]),
    ('T30', 4, '2027-07-08', 18, '06:00', '06:00', [(33.100947, -118.30805)]),
]


def distance(a, b):
    lat, lon, phi, lam = map(math.radians, (*a, *b))
    angle = math.acos(math.sin(lat)*math.sin(phi) + math.cos(lat)*math.cos(phi)*math.cos(lam-lon))
    return angle * 6371000 / 1852


def local(day, clock, offset=0):
    date = dt.datetime.fromisoformat(day + "T" + clock).replace(tzinfo=PACIFIC)
    return int((date + dt.timedelta(days=offset)).timestamp()) * 1000


async def check_returns(pg):
    results = await pg.evaluate("""rows => rows.map(([port, day, speed, now, today, entry, points]) => {
        const light = sfcT.num.sunTimes(new Date(day + 'T20:00:00Z'), ...port);
        const sun = { dawn: +light.dawn, rise: +light.rise, set: +light.set };
        const nm = points.map(p => sfcT.mapNow.distance(port, p) / 1852);
        const dawnAtStop = +sfcT.num.sunTimes(new Date(day + 'T20:00:00Z'), ...points[0]).dawn;
        const first = {nm:nm[0], lat:points[0][0], lon:points[0][1]};
        const from = sfcT.plan.planStart(sun, first, speed, today, now);
        return { ...sun, dawnAtStop, from, ...sfcT.plan.planReturn(sun, from, Math.max(...nm), speed, false, day, entry) };
    })""", [[PORTS[i], day, speed, local(day, start or "09:00", 0 if start else -1), bool(start), entry, choices]
             for _, i, day, speed, start, entry, choices in TRIPS])
    limited = []
    assert len(results) == len(TRIPS) == 30
    for case, result in zip(TRIPS, results):
        name, i, day, speed, start, entry, choices = case
        minutes = [distance(PORTS[i], stop) * 60 / speed for stop in choices]
        depart = local(day, start) if start else math.ceil(result["dawnAtStop"]/60000 - minutes[0]) * 60000
        assert depart == result["from"], (name, depart, result)
        if not start:
            # Use the first whole departure minute that won't put the boat there before dawn.
            arrival = depart + minutes[0] * 60000
            assert 0 <= arrival - result["dawnAtStop"] < 60000, (name, arrival, result)
        if entry:
            # T30 is the current single rollover of a clock-only field. 48h input is a separate issue.
            tomorrow = local(day, entry) <= depart
            expected = local(day, entry, int(tomorrow))
        else:
            # Both bounds must fit inside the minute displayed to the skipper.
            longest = max(minutes) * 60000
            trip_end = depart + 2 * longest
            after_sunset = result["set"] + longest
            expected = math.ceil(max(trip_end, after_sunset) / 60000) * 60000
            assert result["back"] >= max(trip_end, after_sunset), (name, result)
            assert result["back"] % 60000 == 0, (name, result)
            if depart + longest >= result["set"]:
                limited.append(name)
            assert result["runOnly"] == (name in limited), (name, result)
        assert result["back"] == expected, (name, expected, result)
        assert result["nextDay"] == (expected >= local(day, "00:00", 1)), (name, result)
    assert limited == ["T05", "T11", "T17", "T23", "T29"], limited
    print("PASS all 30 trip returns, minimum round trips", limited)
    edge = await pg.evaluate("""() => {
      const at = time => Date.parse('2027-01-20T' + time + '-08:00');
      const calc = (when, radius, bay = false) => sfcT.plan.planReturn(
        {set:at('17:00')}, at(when), radius, 10, bay, '2027-01-20', '');
      return [calc('16:00', 10), calc('23:15:01', 5), calc('18:00', 5, true),
              calc('18:00', 0), calc('18:00', NaN), calc('16:30', 12)];
    }""")
    assert edge[0]["runOnly"] and edge[0]["back"] == local("2027-01-20", "18:00")
    assert edge[1]["nextDay"] and edge[1]["back"] == local("2027-01-21", "00:16")
    assert all(row["back"] is None for row in edge[2:5])
    assert edge[5]["back"] == local("2027-01-20", "18:54")
    # The leg is exactly 60m36s. An exact minute stays put, one ms
    # over rolls forward, and two fractions can add up to more than a minute.
    returns = await pg.evaluate("""() => [24000, 24001, 50000].map(offset =>
        sfcT.plan.planReturn({set: Date.parse('2027-01-20T17:00-08:00') + offset},
            Date.parse('2027-01-20T14:00-08:00'), 10.1, 10, false, '2027-01-20', '').back)
    """)
    assert returns == [local("2027-01-20", t) for t in ["18:01", "18:02", "18:02"]], returns
    starts = await pg.evaluate("""() => {
        const sun = {dawn:Date.parse('2027-01-20T06:30-08:00'), rise:Date.parse('2027-01-20T07:00-08:00')};
        const start = (first, now, today = false) => sfcT.plan.planStart(sun, first, 20, today, now);
        const stop = {lat:32.6, lon:-117.5, nm:10};
        const previous = Date.parse('2027-01-19T10:00-08:00'), late = Date.parse('2027-01-20T11:22:33-08:00');
        return [start(null, previous), start({...stop, inBay:true}, previous),
                start(stop, late), start(stop, previous, true)];
    }""")
    assert starts == [local("2027-01-20", "00:00")] * 2 + [
        local("2027-01-20", "11:22:33"), local("2027-01-19", "10:00")], starts
    # With a sub-minute run, a later whole minute can fall after harbor dawn.
    nearby = await pg.evaluate("""() => {
        const light = sfcT.num.sunTimes(new Date('2027-06-21T20:00Z'), 32.759, -117.2563);
        return sfcT.plan.planStart({dawn:+light.dawn, rise:+light.rise},
            {lat:32.759, lon:-117.2565, nm:0.01}, 20, false, Date.parse('2027-06-20T10:00-07:00'));
    }""")
    assert nearby == local("2027-06-21", "05:14"), nearby
