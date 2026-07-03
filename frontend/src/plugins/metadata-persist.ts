/**
 * Metadata persistence plugin.
 *
 * Reads and writes K8s resource configuration to notebook metadata
 * (notebook.metadata.k8s_resources) so that the last-used configuration
 * is restored when the user reopens a notebook.
 */

import {
  JupyterFrontEnd,
  JupyterFrontEndPlugin,
} from '@jupyterlab/application';
import { INotebookTracker, NotebookPanel } from '@jupyterlab/notebook';
import { ISettingRegistry } from '@jupyterlab/settingregistry';

/**
 * Key for storing resource config in notebook metadata.
 */
const METADATA_KEY = 'k8s_resources';

/**
 * Resource config stored in notebook metadata.
 */
export interface IK8sResourceMetadata {
  spec_name: string;
  allocated_at: string;
  kernel_id?: string;
  pod_name?: string;
  namespace?: string;
}

/**
 * Read the saved K8s resource config from a notebook's metadata.
 */
export function getResourceMetadata(notebookPanel: NotebookPanel): IK8sResourceMetadata | null {
  const metadata = notebookPanel.context.model.metadata as Record<string, any>;
  if (!metadata) {
    return null;
  }
  const k8sMeta = metadata[METADATA_KEY];
  if (k8sMeta && typeof k8sMeta === 'object') {
    return k8sMeta as IK8sResourceMetadata;
  }
  return null;
}

/**
 * Write K8s resource config to a notebook's metadata.
 */
export function setResourceMetadata(
  notebookPanel: NotebookPanel,
  config: IK8sResourceMetadata
): void {
  const metadata = notebookPanel.context.model.metadata as Record<string, any>;
  if (metadata) {
    metadata[METADATA_KEY] = config;
  }
}

/**
 * Clear K8s resource config from a notebook's metadata.
 */
export function clearResourceMetadata(notebookPanel: NotebookPanel): void {
  const metadata = notebookPanel.context.model.metadata as Record<string, any>;
  if (metadata) {
    delete metadata[METADATA_KEY];
  }
}

/**
 * Get the last-used resource spec name for a notebook.
 */
export function getLastUsedSpec(notebookPanel: NotebookPanel): string | null {
  const meta = getResourceMetadata(notebookPanel);
  return meta?.spec_name || null;
}

/**
 * Update the resource metadata when a kernel is allocated.
 */
export function updateAllocationMetadata(
  notebookPanel: NotebookPanel,
  specName: string,
  kernelId: string,
  podName: string,
  namespace: string
): void {
  setResourceMetadata(notebookPanel, {
    spec_name: specName,
    allocated_at: new Date().toISOString(),
    kernel_id: kernelId,
    pod_name: podName,
    namespace,
  });
}

/**
 * Metadata persistence plugin.
 *
 * When a notebook is opened, this plugin restores the last-used
 * resource configuration from metadata, making it available as
 * the default selection in the resource dialog.
 */
export const metadataPersistPlugin: JupyterFrontEndPlugin<void> = {
  id: 'notebook-ide:metadata-persist',
  autoStart: true,
  requires: [INotebookTracker],
  optional: [ISettingRegistry],
  activate: (
    app: JupyterFrontEnd,
    tracker: INotebookTracker,
    settingRegistry: ISettingRegistry | null
  ) => {
    console.log('Notebook IDE: metadata-persist plugin activated');

    // When a notebook is opened, restore metadata
    tracker.currentChanged.connect((_, panel) => {
      if (!panel) {
        return;
      }

      panel.context.ready.then(() => {
        const meta = getResourceMetadata(panel);
        if (meta) {
          console.log(
            `Notebook IDE: Restored resource config for ${panel.context.path}`,
            meta
          );
        }
      });
    });

    // Save metadata before notebook is saved
    tracker.widgetAdded.connect((_, panel) => {
      panel.context.ready.then(() => {
        // Listen for save events to persist metadata
        panel.context.saveState.connect((sender, saveState) => {
          if (saveState === 'started') {
            // Metadata is already in the model, just confirm it's saved
            const meta = getResourceMetadata(panel);
            if (meta) {
              console.log('Notebook IDE: Saving resource metadata with notebook');
            }
          }
        });
      });
    });
  },
};

export default metadataPersistPlugin;
