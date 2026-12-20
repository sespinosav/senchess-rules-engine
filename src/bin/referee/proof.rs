//! FIPS 204 at the transport boundary. Cached keys never cache an authorization.
use base64::{Engine, engine::general_purpose::STANDARD};
use fips204::{
    ml_dsa_44::{KG, PrivateKey, PublicKey},
    traits::{KeyGen, SerDes, Signer, Verifier},
};
use serde_json::{Value, json};
use std::cell::RefCell;

thread_local! {
    static KEYS: RefCell<Vec<(String,PublicKey)>> = const { RefCell::new(Vec::new()) };
    static HOST: RefCell<Option<(String,PrivateKey)>> = const { RefCell::new(None) };
}

pub fn verify(v: &Value) -> Option<Value> {
    let raw = v["public_key"].as_str()?;
    let sig = STANDARD
        .decode(v["signature"].as_str()?)
        .ok()?
        .try_into()
        .ok()?;
    let msg = v["message"].as_str()?.as_bytes();
    KEYS.with_borrow_mut(|keys| {
        if let Some((_, key)) = keys.iter().find(|(id, _)| id == raw) {
            return Some(json!(key.verify(msg, &sig, &[])));
        }
        let pk = PublicKey::try_from_bytes(STANDARD.decode(raw).ok()?.try_into().ok()?).ok()?;
        if !pk.verify(msg, &sig, &[]) {
            return Some(json!(false));
        }
        if keys.len() == 32 {
            keys.remove(0);
        }
        keys.push((raw.to_owned(), pk));
        Some(json!(true))
    })
}

// Only the demo consumer's private subprocess initializes a signing key.
pub fn sign(v: &Value) -> Option<Value> {
    HOST.with_borrow_mut(|host| {
        if let Some(seed) = v["seed"].as_str() {
            let (pk, sk) = KG::keygen_from_seed(&STANDARD.decode(seed).ok()?.try_into().ok()?);
            *host = Some((STANDARD.encode(pk.into_bytes()), sk));
        }
        let (pk, sk) = host.as_ref()?;
        let sig = sk.try_sign(v["message"].as_str()?.as_bytes(), &[]).ok()?;
        Some(json!({"signature":STANDARD.encode(sig),"public_key":pk}))
    })
}
