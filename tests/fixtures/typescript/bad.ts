export function saveUser(payload: Record<string, any>): any {
  payload["name"] = payload["name"];
  return payload;
}

export function loadUser(raw: string) {
  const data = JSON.parse(raw);
  return data["id"];
}

export function createUser(name, age) {
  return { name, age };
}

export function setStatus(status: string): void {
  const current: string = status;
  console.log(current);
}

export function widen(value: unknown): unknown {
  return value as any;
}

export function emit(event: string, ...args: any[]): void {
  console.log(event, args);
}

type Loose = { [key: string]: any };
