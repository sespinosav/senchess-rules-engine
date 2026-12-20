"""Generate the public JSON Schema and internal record schemas from small composable definitions."""

from pathlib import Path
import json


def obj(fields, optional=""):
    return dict(
        type="object",
        properties=fields,
        required=[k for k in fields if k not in optional.split()],
        additionalProperties=False,
    )


def arr(x):
    return dict(type="array", items=x)


def nullable(x):
    return dict(anyOf=[x, {"type": "null"}])


def enum(v):
    return dict(enum=v.split())


def ref(k):
    return {"$ref": "#/$defs/" + k}


def pattern(v):
    return dict(type="string", pattern=v)


def val(v):
    return dict(const=v)


s = {"type": "string"}
n = {"type": "integer", "minimum": 0}
b = {"type": "boolean"}
i = {"type": "integer"}
seat = enum("w b")
uid = pattern("^(usr|gst)_[0-9a-f-]{36}$")
gid = pattern("^gm_[0-9a-f-]{36}$")
actor = pattern("^((usr|gst)_[0-9a-f-]{36}|bot_[a-z0-9]{1,32}_[a-z0-9_]{1,48})$")
uci = pattern("^[a-h][1-8][a-h][1-8][qrbn]?$")
square = nullable(pattern("^[a-h][1-8]$"))
mode = enum("pvp pve free_play")
reason = nullable(
    enum(
        "checkmate stalemate timeout resignation draw_agreement threefold_repetition fifty_move_rule insufficient_material dead_position abandonment abort analysis_closed fivefold_repetition seventy_five_move_rule"
    )
)
stage = obj(dict(moves=nullable(n), initial_ms=n, increment_ms=n), "increment_ms")
defs = {}
formats = {
    "unlimited": {},
    "sudden_death": dict(initial_ms=n),
    "fischer": dict(initial_ms=n, increment_ms=n),
    "bronstein": dict(initial_ms=n, delay_ms=n),
    "simple_delay": dict(initial_ms=n, delay_ms=n),
    "byoyomi": dict(initial_ms=n, period_ms=n, periods=n),
    "multistage": dict(stages=arr(stage)),
    "correspondence": dict(days_per_move=n),
}
defs["Control"] = dict(
    oneOf=[
        obj(
            dict(
                type=val(k),
                white_config=obj(v, "increment_ms delay_ms"),
                black_config=obj(v, "increment_ms delay_ms"),
            ),
            "black_config" + (" white_config" if k == "unlimited" else ""),
        )
        for k, v in formats.items()
    ]
)
defs["Clock"] = nullable(
    obj(
        dict(
            white_ms=n,
            black_ms=n,
            last_move_at=n,
            running_for=nullable(seat),
            active_delay_remaining_ms=n,
            white_stage=n,
            black_stage=n,
            white_byoyomi_periods=n,
            black_byoyomi_periods=n,
        )
    )
)
defs["Player"] = obj(
    dict(
        actor_id=nullable(actor),
        type=enum("human engine"),
        rating=nullable(i),
        connected=b,
        engine_profile=nullable(s),
    )
)
position = dict(
    fen=s, ply=n, in_check=b, checked_king_square=square, legal_moves=arr(uci)
)
defs["Board"] = obj(
    dict(
        **position,
        turn=seat,
        fullmove_number=n,
        halfmove_clock=n,
        moves_uci=arr(uci),
        moves_san=arr(s),
        position_hashes=arr(pattern("^[0-9a-f]{16}$")),
        claim_moves={
            "type": "object",
            "propertyNames": uci,
            "additionalProperties": arr(enum("threefold fiftyMove")),
        },
        claimable=arr(enum("threefold fiftyMove"))
    )
)
defs["Result"] = obj(dict(winner=nullable(enum("white black draw")), reason=reason))
tele = dict(
    ply=n,
    uci=uci,
    san=s,
    elapsed_ms=n,
    server_received_at=n,
    is_engine=b,
    eval_cp=nullable(i),
    engine_ns=n,
)
defs["Telemetry"] = obj(tele)
defs["Game"] = obj(
    dict(
        game_id=gid,
        mode=mode,
        rated=val(False),
        status=enum(
            "CREATED WAITING_FOR_OPPONENT IN_PROGRESS DRAW_OFFERED FINISHED ABORTED"
        ),
        created_at=n,
        updated_at=n,
        started_at=nullable(n),
        ended_at=nullable(n),
        initial_fen=s,
        is_custom_fen=b,
        players=obj(dict(white=ref("Player"), black=ref("Player"))),
        board=ref("Board"),
        time_control=ref("Control"),
        clock=ref("Clock"),
        draw_offer=nullable(
            obj(dict(offered_by=seat, offered_at_ply=n, expires_at=nullable(n)))
        ),
        move_telemetry=arr(ref("Telemetry")),
        result=ref("Result"),
    )
)
defs["HotRecord"] = obj(
    dict(
        state=ref("Game"),
        deadline=nullable(n),
        invite=nullable(s),
        expected=nullable(actor),
        peers={"type": "object", "additionalProperties": s},
        offline={"type": "object", "additionalProperties": n},
        idle=n,
        penalized_ply=n,
    ),
    "penalized_ply",
)
auth = dict(protocol=val(1), actor_id=actor, token=s)
room = dict(**auth, game_id=gid)
defs["Practice"] = obj(
    dict(protocol=val(1), fen=nullable(s), moves=arr(uci), uci=nullable(uci)),
    "fen moves uci",
)
defs["Create"] = obj(
    dict(
        **auth,
        type=val("game.create"),
        initial_fen=s,
        mode=mode,
        rated=val(False),
        players=obj(dict(white=actor, black=nullable(actor)), "white black"),
        time_control=nullable(ref("Control"))
    ),
    "actor_id token initial_fen mode rated players time_control",
)
defs["Join"] = obj(dict(**room, type=val("game.join"), invite=s), "actor_id token")
defs["Move"] = obj(
    dict(**room, type=val("move.submit"), uci=uci, ply=n, client_sent_at=n),
    "client_sent_at",
)
defs["Action"] = obj(
    dict(
        **room,
        type=val("game.action"),
        intended_uci=uci,
        ply=n,
        action=enum(
            "resign offer_draw accept_draw decline_draw abort takeback_request close_analysis claim_draw"
        )
    ),
    "intended_uci ply",
)
defs["Action"]["allOf"] = [
    {"if": {"required": ["intended_uci"]}, "then": {"required": ["ply"]}},
    {
        "if": {"anyOf": [{"required": ["ply"]}, {"required": ["intended_uci"]}]},
        "then": {"properties": {"action": val("claim_draw")}},
    },
]
defs["Sync"] = obj(dict(**room, type=val("sync.request")))
defs["Ingress"] = dict(
    oneOf=[ref(k) for k in "Practice Create Join Move Action Sync".split()]
)
defs["Success"] = obj(
    dict(
        type=enum(
            "game.created game.started move.accepted draw.offered draw.declined game.ended sync.state"
        ),
        game=ref("Game"),
        server_time=n,
        actor_id=actor,
        token=s,
        invite=s,
        telemetry_omitted=b,
        claim_rejected=b,
        penalty_ms=n,
        san=s,
        clock=ref("Clock"),
        **position
    ),
    "actor_id token invite telemetry_omitted claim_rejected penalty_ms san clock fen ply in_check checked_king_square legal_moves",
)
defs["Rejection"] = obj(
    dict(
        type=val("error"),
        code=enum(
            "INVALID_INITIAL_FEN INVALID_TIME_CONTROL ILLEGAL_MOVE OUT_OF_TURN STALE_PLY GAME_NOT_ACTIVE GAME_ALREADY_FINISHED CLOCK_EXPIRED INVALID_ACTION UNAUTHORIZED_ACTOR ROOM_FULL LIMIT"
        ),
        game_id=nullable(gid),
        sync_fen=nullable(s),
        ply=nullable(n),
        in_check=nullable(b),
        checked_king_square=square,
        clock=ref("Clock"),
        server_time=nullable(n),
    )
)
defs["TransportError"] = obj(
    dict(
        code=enum("UNAVAILABLE BAD_REQUEST LIMIT ILLEGAL_MOVE GAME_OVER INVALID_FEN"),
        ply=n,
    ),
    "ply",
)
defs["PracticeState"] = obj(
    dict(
        protocol=val(1),
        version=n,
        fen=s,
        position_hash=s,
        check=b,
        in_check=b,
        checked_king_square=square,
        sideToMove=enum("white black"),
        clock=val(None),
        legal=arr(uci),
        san=arr(s),
        engineNs=nullable(n),
        totalNs=n,
        claim_moves={
            "type": "object",
            "propertyNames": uci,
            "additionalProperties": arr(enum("threefold fiftyMove")),
        },
        claimable=arr(enum("threefold fiftyMove")),
        status=enum(
            "playing checkmate stalemate insufficient deadPosition fivefold seventyFive"
        ),
    )
)
defs["Response"] = dict(
    oneOf=[ref(k) for k in "Success Rejection TransportError PracticeState".split()]
)
defs["Timer"] = obj(dict(type=val("timeout"), game_id=gid))
defs["DynamoItem"] = dict(
    oneOf=[
        obj(dict(pk=gid, kind=val("game"), game=ref("Game"))),
        obj(
            dict(
                pk=s,
                kind=val("history"),
                actor_id=actor,
                game_id=gid,
                ended_at=n,
                mode=mode,
                result=ref("Result"),
            )
        ),
    ]
)
defs["Parquet"] = obj(
    dict(
        game_id=gid,
        initial_fen=s,
        result=reason,
        winner=nullable(s),
        final_fen=s,
        time_control=enum(" ".join(formats)),
        created_at=n,
        ended_at=n,
        is_custom_fen=b,
        rated=val(False),
        **{k: nullable(v) for k, v in tele.items()}
    )
)
Path("docs/protocol.schema.json").write_text(
    json.dumps(
        {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "$defs": defs,
            "$ref": "#/$defs/Ingress",
        },
        indent=2,
    )
    + "\n"
)
