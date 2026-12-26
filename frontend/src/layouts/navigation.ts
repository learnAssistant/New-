export const groups = [
  { name: 'Talk', items: [{ label: 'Chat', path: 'chat', icon: 'chat', milestone: 4 }] },
  { name: 'Workspace', items: [{label:'Tasks',path:'tasks',icon:'tasks',milestone:2},{label:'Notes',path:'notes',icon:'notes',milestone:2},{label:'Calendar',path:'calendar',icon:'calendar',milestone:3},{label:'Files',path:'files',icon:'folder',milestone:3}] },
  { name: 'Knowledge', items: [{label:'Documents',path:'documents',icon:'document',milestone:6}] },
  { name: 'Automation', items: [{label:'Jobs',path:'jobs',icon:'clock',milestone:4},{label:'Runs',path:'runs',icon:'history',milestone:7},{label:'Workflows',path:'workflows',icon:'workflow',milestone:9},{label:'Assistants',path:'assistants',icon:'bot',milestone:5}] },
  { name: 'Trust', items: [{label:'Approvals',path:'approvals',icon:'shield',milestone:8},{label:'Rules',path:'rules',icon:'rules',milestone:8},{label:'Audit log',path:'audit',icon:'history',milestone:8},{label:'Memory',path:'memory',icon:'notes',milestone:7},{label:'Privacy',path:'privacy',icon:'key',milestone:8}] },
  { name: 'System', items: [{label:'Usage & cost',path:'usage',icon:'chart',milestone:5},{label:'Models',path:'models',icon:'bot',milestone:5},{label:'Quality & health',path:'quality',icon:'chart',milestone:10},{label:'Settings',path:'settings',icon:'settings',milestone:1}] },
]
export const pages = groups.flatMap(group => group.items)
