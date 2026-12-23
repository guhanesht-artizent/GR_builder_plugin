import { lazy } from 'react';
import { definePage } from './definePage';

export const usersPages = {
  users: definePage({
    component: lazy(async () => {
      const module = await import('@/pages/users');
      return { default: module.UsersListPage };
    }),
    decodeParams: () => ({}),
  }),
};
