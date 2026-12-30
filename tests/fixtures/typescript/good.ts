type Status = "pending" | "ready";

interface UserPayload {
  name: string;
  age: number;
}

interface User {
  name: string;
  age: number;
  status: Status;
}

export function saveUser(payload: UserPayload): void {
  const name = payload.name;
  console.log(name);
}

export function loadUser(raw: string): User {
  return UserSchema.parse(JSON.parse(raw));
}

export function createUser(name: string, age: number): User {
  return { name, age, status: "pending" };
}

export function setStatus(status: Status): void {
  console.log(status);
}

declare const UserSchema: { parse(value: unknown): User };
