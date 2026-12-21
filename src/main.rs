#![forbid(unsafe_code)]
use base64::{Engine, engine::general_purpose::STANDARD};
use lambda_runtime::{Error, LambdaEvent, service_fn};
use serde_json::{Value, json};

fn socket_host() -> &'static str {
    static HOST: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    HOST.get_or_init(|| {
        let id = std::env::var("SOCKET_API_ID").expect("missing WebSocket API ID");
        assert!(!id.is_empty() && id.bytes().all(|b| b.is_ascii_alphanumeric()));
        format!("{id}.execute-api.us-east-1.amazonaws.com")
    })
}

fn response(status: u16, mime: &str, body: String, binary: bool) -> Value {
    json!({"statusCode":status,"isBase64Encoded":binary,"headers":{
 "content-type":mime,"cache-control":if binary{"public,max-age=86400"}else{"no-store"},
 "content-security-policy":format!("default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; connect-src 'self' wss://{}; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",socket_host()),
 "x-content-type-options":"nosniff","referrer-policy":"no-referrer","strict-transport-security":"max-age=31536000"
 },"body":body})
}
fn route(e: &Value) -> Value {
    let path = e["rawPath"].as_str().unwrap_or("");
    let method = e["requestContext"]["http"]["method"].as_str().unwrap_or("");
    let ws = e["requestContext"]["eventType"] == "MESSAGE";
    if ws || (method == "POST" && path == "/v1/play") {
        let raw = e["body"].as_str().unwrap_or("");
        let decoded;
        let body = if e["isBase64Encoded"] == true {
            decoded = STANDARD.decode(raw).unwrap_or_default();
            std::str::from_utf8(&decoded).unwrap_or("")
        } else {
            raw
        };
        let (code, result) = senchess_rules_engine::evaluate(body);
        return response(
            if ws { 200 } else { code },
            "application/json",
            result.to_string(),
            false,
        );
    }
    if method == "GET" {
        macro_rules! file {
            ($name:literal,$mime:literal) => {
                return response(
                    200,
                    $mime,
                    STANDARD.encode(include_bytes!(concat!("../web/", $name))),
                    true,
                )
            };
        }
        match path {
            "/" => {
                return response(
                    200,
                    "text/html; charset=utf-8",
                    include_str!("../web/index.html").into(),
                    false,
                );
            }
            "/protocol.schema.json" => {
                return response(
                    200,
                    "application/json",
                    include_str!("../docs/protocol.schema.json").into(),
                    false,
                );
            }
            "/owner.py" => {
                return response(
                    200,
                    "text/plain; charset=utf-8",
                    include_str!("../web/owner.py").into(),
                    false,
                );
            }
            "/mate.svg" => {
                return response(
                    200,
                    "image/svg+xml",
                    include_str!("../web/mate.svg").into(),
                    false,
                );
            }
            "/doc.css" => {
                return response(
                    200,
                    "text/css",
                    include_str!("../web/doc.css").into(),
                    false,
                );
            }
            "/doc.js" => {
                return response(
                    200,
                    "text/javascript",
                    include_str!("../web/doc.js").into(),
                    false,
                );
            }
            "/doc/" => {
                return response(
                    200,
                    "text/html; charset=utf-8",
                    include_str!("../web/doc.html").replace("__SOCKET_HOST__", socket_host()),
                    false,
                );
            }
            "/doc" => {
                return response(
                    200,
                    "text/html; charset=utf-8",
                    include_str!("../web/doc.html").replace("__SOCKET_HOST__", socket_host()),
                    false,
                );
            }
            "/health" => {
                return response(
                    200,
                    "application/json",
                    json!({"ok":true,"version":env!("CARGO_PKG_VERSION")}).to_string(),
                    false,
                );
            }
            "/rules-1.wasm" => {
                file!("rules-1.wasm", "application/wasm")
            }
            "/feedback.js" => {
                return response(
                    200,
                    "text/javascript; charset=utf-8",
                    include_str!("../web/feedback.js").into(),
                    false,
                );
            }
            "/app.js" => {
                return response(
                    200,
                    "text/javascript; charset=utf-8",
                    include_str!("../web/app.js").replace("__SOCKET_HOST__", socket_host()),
                    false,
                );
            }
            "/style.css" => {
                return response(
                    200,
                    "text/css",
                    include_str!("../web/style.css").into(),
                    false,
                );
            }
            "/cinzel.woff" => file!("cinzel.woff", "font/woff"),
            "/spectral.woff" => file!("spectral.woff", "font/woff"),
            "/sans.woff" => file!("sans.woff", "font/woff"),
            "/bold.woff" => file!("bold.woff", "font/woff"),
            "/king.webp" => file!("king.webp", "image/webp"),
            "/mark.png" => file!("mark.png", "image/png"),
            _ => {}
        }
    }
    response(
        404,
        "application/json",
        json!({"code":"NOT_FOUND"}).to_string(),
        false,
    )
}
#[tokio::main(flavor = "current_thread")]
async fn main() -> Result<(), Error> {
    lambda_runtime::run(service_fn(|event: LambdaEvent<Value>| async move {
        Ok::<_, Error>(route(&event.payload))
    }))
    .await
}
