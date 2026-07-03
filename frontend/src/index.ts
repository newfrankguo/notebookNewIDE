/**
 * Notebook IDE Frontend Extension
 *
 * JupyterLab extension for cloud multi-user Notebook IDE with K8s lazy kernel creation.
 *
 * This extension:
 *   - Intercepts the "Run Cell" command to implement lazy kernel creation
 *   - Shows a resource configuration dialog for selecting K8s resource specs
 *   - Displays pod creation progress (quota validation -> PVC -> Pod -> kernel registration)
 *   - Shows kernel/pod status in the status bar
 *   - Persists resource configuration to notebook metadata
 */

import {
  JupyterFrontEndPlugin,
  JupyterFrontEnd,
} from '@jupyterlab/application';

import { runInterceptorPlugin } from './plugins/run-interceptor';
import { resourceDialogPlugin } from './plugins/resource-dialog';
import { kernelStatusPlugin } from './plugins/kernel-status';
import { metadataPersistPlugin } from './plugins/metadata-persist';

/**
 * Notebook IDE extension plugins.
 *
 * All plugins are auto-started. The order matters:
 *   1. metadata-persist: Restore saved resource config from notebook metadata
 *   2. run-interceptor: Intercept Run Cell command for lazy kernel creation
 *   3. resource-dialog: Provide resource config dialog and allocation flow
 *   4. kernel-status: Status bar widget showing pod/kernel state
 */
const plugins: JupyterFrontEndPlugin<void>[] = [
  metadataPersistPlugin,
  runInterceptorPlugin,
  resourceDialogPlugin,
  kernelStatusPlugin,
];

/**
 * The extension entry point.
 *
 * This is called by JupyterLab when the extension is loaded.
 * It activates all plugins.
 */
export default plugins;

/**
 * Alternative single-plugin entry point for simpler activation.
 */
const notebookIdeExtension: JupyterFrontEndPlugin<void> = {
  id: 'notebook-ide:extension',
  autoStart: true,
  activate: (app: JupyterFrontEnd) => {
    console.log('Notebook IDE extension activated');
    console.log('JupyterLab version:', app.name);
  },
};

export { notebookIdeExtension };
