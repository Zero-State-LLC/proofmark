export function loadUser(raw) {
  const data = JSON.parse(raw);
  return data["id"];
}

export function widen(value) {
  return /** @type {any} */ (value);
}
