// Stage 1: create the empty project, then reopen its on-disk .eprj3 via CLI.
// args: { "projectName": "lc-stage1-minimal-<timestamp>" }
const name = __CLI__.args.projectName;
if (!/^[a-zA-Z0-9-]+$/.test(name)) throw new Error('Invalid projectName');
const projectUuid = await eda.dmt_Project.createProject(
  name, name, undefined, undefined,
  'Stage 1 minimal JSON to EDA verification', undefined, 'eprj3'
);
if (!projectUuid) throw new Error('createProject returned undefined');
return {projectUuid, projectName: name, projectPaths: await eda.sys_FileSystem.getProjectsPaths()};
