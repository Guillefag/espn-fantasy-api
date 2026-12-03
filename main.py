from fastapi import FastAPI
from espn_api.basketball import League
import os

app = FastAPI()

LEAGUE_ID = int(os.getenv("LEAGUE_ID"))
YEAR = 2027
ESPN_S2 = os.getenv("ESPN_S2")
SWID = os.getenv("SWID")

def get_league():
    return League(league_id=LEAGUE_ID, year=YEAR, espn_s2=ESPN_S2, swid=SWID)

@app.get("/mi-plantel/{team_id}")
def mi_plantel(team_id: int):
    league = get_league()
    team = league.get_team_data(team_id)
    jugadores = []
    for p in team.roster:
        jugadores.append({
            "nombre": p.name,
            "posicion": p.position,
            "equipo_nba": p.proTeam,
            "estado_lesion": p.injuryStatus,
            "lesionado": p.injured,
            "promedio_pts": round(p.avg_points, 1) if hasattr(p, 'avg_points') and p.avg_points else 0
        })
    return {"equipo": team.team_name, "record": f"{team.wins}-{team.losses}", "plantel": jugadores}

@app.get("/agentes-libres")
def agentes_libres(cantidad: int = 25):
    league = get_league()
    fas = league.free_agents(size=cantidad)
    return [
        {
            "nombre": p.name,
            "posicion": p.position,
            "equipo_nba": p.proTeam,
            "estado_lesion": p.injuryStatus,
            "promedio_pts": round(p.avg_points, 1) if hasattr(p, 'avg_points') and p.avg_points else 0
        } for p in fas
    ]


# The shared panel reads only team 9 and its opponent through this service route.
# The bearer lives in the site's secret store. Only its verifier is deployed here.
from fastapi import Header, HTTPException
from fastapi.responses import JSONResponse
import hashlib
import hmac
import requests

_MATCH_VERIFIER = "4b58727d69cdf52762e5b911e0891dff0bda69fdb117bc9a836128dfe9bd61e2"

@app.get("/enfrentamiento/actual")
def enfrentamiento_actual(authorization: str = Header(default="")):
    token = authorization.removeprefix("Bearer ")
    if token == authorization or not hmac.compare_digest(
        hashlib.sha256(token.encode()).hexdigest(), _MATCH_VERIFIER
    ):
        raise HTTPException(status_code=401, detail="Se requiere el acceso del panel.")
    target = f"https://lm-api-reads.fantasy.espn.com/apis/v3/games/fba/seasons/{YEAR}/segments/0/leagues/{LEAGUE_ID}"
    try:
        response = requests.get(
            target, params={"view": ["mTeam", "mRoster", "mSettings", "mMatchupScore"]},
            cookies={"SWID": os.environ["SWID"], "espn_s2": os.environ["ESPN_S2"]},
            timeout=20, allow_redirects=False,
        )
        response.raise_for_status()
        source = response.json()
        periods = source["settings"]["scheduleSettings"].get("matchupPeriods", {})
        current = source["status"]["currentMatchupPeriod"]
        matches = []
        ids = {9}
        for match in source.get("schedule", []):
            sides = {k: {field: side.get(field) for field in ("teamId", "totalPoints", "totalPointsLive")}
                     for k in ("home", "away") if (side := match.get(k))}
            if match.get("matchupPeriodId") != current or not any(s["teamId"] == 9 for s in sides.values()):
                continue
            for k in sides:
                sides[k]["scoringDays"] = [int(d) for d in match[k].get("pointsByScoringPeriod", {})]
            matches.append({**sides, "matchupPeriodId": current, "winner": match.get("winner")})
            ids.update(s["teamId"] for s in sides.values())
        teams = []
        for team in source["teams"]:
            if team["id"] not in ids:
                continue
            entries = []
            for entry in team.get("roster", {}).get("entries", []):
                p = entry.get("playerPoolEntry", {}).get("player")
                if not p:
                    continue
                fields = {k: p.get(k) for k in ("id", "fullName", "defaultPositionId", "proTeamId", "injuryStatus", "injured")}
                fields["stats"] = [{k: stat.get(k) for k in ("id", "seasonId", "scoringPeriodId", "statSourceId", "statSplitTypeId", "appliedAverage")}
                                   for stat in p.get("stats", []) if stat.get("seasonId") == YEAR and stat.get("scoringPeriodId") == 0]
                entries.append({"lineupSlotId": entry.get("lineupSlotId"), "playerPoolEntry": {"player": fields}})
            teams.append({**{k: team.get(k) for k in ("id", "name", "location", "nickname")}, "roster": {"entries": entries}})
        return JSONResponse({"scoringPeriodId": source.get("scoringPeriodId"), "status": {"currentMatchupPeriod": current}, "schedule": matches, "teams": teams,
                             "settings": {"scheduleSettings": {"matchupPeriods": periods}}},
                            headers={"Cache-Control": "private, no-store", "Vary": "Authorization"})
    except (requests.RequestException, KeyError, TypeError, ValueError):
        raise HTTPException(status_code=502, detail="ESPN no pudo entregar el cruce actual.")
