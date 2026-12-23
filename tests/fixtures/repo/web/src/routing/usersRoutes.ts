export const usersRoutes = {
  users: {
    path: '/users',
    target: 'react',
    blazorPath: '/User/List',
    pageType: 'userList',
  },
  usersBlazorOnly: {
    path: '/legacy-users',
    target: 'blazor',
    blazorPath: '/User/Legacy',
  },
};
