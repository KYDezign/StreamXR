import topology from '../../core/ui_topology.json';
export const { groups, routes, coreAreas, coreTabs, providers, forms, surfaces, presentation } = topology;
export const destinations = [
  ...routes,
  ...coreTabs.map(tab => ({ ...tab, id: 'core-' + tab.id, parent: 'stream-core' })),
  ...providers.map(provider => ({ id: 'conn-' + provider.id, group:'models', object:'Model',
    label: provider.id === 'ollama' ? 'Подключение Ollama' : 'Настройки ' + provider.label.split(' (')[0] })),
];
export const formFor = object => forms.find(form => form.object === object);
