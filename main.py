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
