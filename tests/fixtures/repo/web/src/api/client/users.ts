import { api } from './http';

export async function fetchUsers() {
  return api.request<unknown[]>('/users', { method: 'GET' });
}

export async function createUser(body: unknown) {
  return api.request('/users', { method: 'POST' });
}
