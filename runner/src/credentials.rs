//! Explicit bearer credentials stay in HTTP headers and process memory.
use reqwest::header::{AUTHORIZATION, HeaderMap, HeaderValue};

pub(crate) fn environment_token() -> Result<Option<String>, String> {
    match std::env::var("POLYFORGE_API_TOKEN") {
        Ok(value) => Ok(Some(value)),
        Err(std::env::VarError::NotPresent) => Ok(None),
        Err(_) => Err("Invalid workspace credential configuration".into()),
    }
}

pub(crate) fn headers(token: Option<&str>) -> Result<HeaderMap, String> {
    let mut headers = HeaderMap::new();
    if let Some(token) = token {
        if !(32..=256).contains(&token.len())
            || !token
                .bytes()
                .all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'-')
        {
            return Err("Invalid workspace credential configuration".into());
        }
        let mut value = HeaderValue::from_str(&format!("Bearer {token}"))
            .map_err(|_| "Invalid workspace credential configuration")?;
        value.set_sensitive(true);
        headers.insert(AUTHORIZATION, value);
    }
    Ok(headers)
}
