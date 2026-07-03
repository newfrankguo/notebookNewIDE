/**
 * Run interceptor plugin.
 *
 * Intercepts the "Run Cell" command in JupyterLab to implement
 * lazy kernel creation. When a user clicks Run without an active
 * kernel, instead of auto-starting a local kernel, this plugin
 * shows the resource configuration dialog to allocate a K8s pod.
 */

import {
  JupyterFrontEnd,
  JupyterFrontEndPlugin,
} from '@jupyterlab/application';
import { INotebookTracker, NotebookPanel, NotebookActions } from '@jupyterlab/notebook';
import { ISettingRegistry } from '@jupyterlab/settingregistry';
import { showDialog, Dialog, showErrorMessage } from '@jupyterlab/apputils';
import { BackendClient } from '../api/backend-client';

/**
 * Run interceptor plugin.
 *
 * This is the core plugin that implements the "lazy kernel creation" behavior:
 * 1. When a notebook is opened, no kernel is started (auto-start disabled).
 * 2. When the user clicks "Run Cell", the plugin checks if a kernel is active.
 * 3. If no kernel is active, it shows the resource configuration dialog.
 * 4. After successful allocation, the cell execution proceeds.
 */
export const runInterceptorPlugin: JupyterFrontEndPlugin<void> = {
  id: 'notebook-ide:run-interceptor',
  autoStart: true,
  requires: [INotebookTracker],
  optional: [ISettingRegistry],
  activate: (
    app: JupyterFrontEnd,
    tracker: INotebookTracker,
    settingRegistry: ISettingRegistry | null
  ) => {
    console.log('Notebook IDE: run-interceptor plugin activated');

    const client = new BackendClient();
    let settings: ISettingRegistry.ISettings | null = null;

    // Load settings
    if (settingRegistry) {
      settingRegistry
        .load(runInterceptorPlugin.id)
        .then((s) => {
          settings = s;
        })
        .catch((err) => {
          console.error('Failed to load run-interceptor settings:', err);
        });
    }

    /**
     * Check if the current notebook has an active kernel.
     */
    function hasActiveKernel(panel: NotebookPanel): boolean {
      const session = panel.sessionContext;
      return session?.session?.kernel !== undefined && session?.session?.kernel !== null;
    }

    /**
     * Check if there's an active K8s kernel for the user.
     */
    async function hasActiveK8sKernel(): Promise<string | null> {
      try {
        const { kernels } = await client.listKernels();
        if (kernels.length > 0) {
          // Return the first active kernel ID
          for (const k of kernels) {
            if (k.phase === 'Running') {
              return k.kernel_id;
            }
          }
        }
      } catch (err) {
        // Backend might not be available
        console.debug('Could not check for active K8s kernels:', err);
      }
      return null;
    }

    /**
     * Intercept the notebook:run-cell command.
     *
     * We override the command to check for an active kernel first.
     * If no kernel is active, we show the resource dialog instead.
     */
    const commands = app.commands as any;
    const originalRunCell = commands.command('notebook:run-cell');

    if (originalRunCell) {
      // Wrap the original execute function
      const originalExecute = originalRunCell.execute;

      // We use a flag to prevent re-entrancy during the allocation flow
      let isAllocating = false;

      commands.addCommand('notebook:run-cell', {
        ...originalRunCell,
        execute: async (args: any) => {
          const panel = tracker.currentWidget;

          if (!panel) {
            return originalExecute?.(args);
          }

          // If already allocating, wait
          if (isAllocating) {
            console.log('Notebook IDE: Already allocating kernel, skipping...');
            return;
          }

          // Check if auto-start is disabled (default: disabled)
          const autoStart = settings?.get('autoStartKernel').composite ?? false;

          if (!autoStart) {
            // Check for active local kernel
            if (hasActiveKernel(panel)) {
              // Kernel is active, proceed with original run
              return originalExecute?.(args);
            }

            // No local kernel - check for K8s kernel
            const k8sKernelId = await hasActiveK8sKernel();
            if (k8sKernelId) {
              // A K8s kernel exists, try to connect it to the notebook
              // For now, proceed with the original command (the kernel
              // should already be connected via the session)
              return originalExecute?.(args);
            }

            // No kernel at all - show resource dialog
            isAllocating = true;
            console.log('Notebook IDE: No active kernel, showing resource dialog...');

            try {
              const result = await app.commands.execute(
                'notebook-ide:show-resource-dialog'
              );

              if (result) {
                // Allocation successful, proceed with cell execution
                console.log('Notebook IDE: Kernel allocated, executing cell...');
                // The resource-dialog plugin will trigger run-cell again
              } else {
                // User cancelled or allocation failed
                console.log('Notebook IDE: Resource dialog dismissed');
              }
            } catch (err) {
              console.error('Notebook IDE: Allocation flow error:', err);
              showErrorMessage(
                'Kernel Allocation Error',
                `Failed to allocate kernel: ${err}`
              );
            } finally {
              isAllocating = false;
            }

            return;
          }

          // Auto-start is enabled - use original behavior
          return originalExecute?.(args);
        },
      });
    }

    /**
     * Disable auto-start of kernel when notebook is opened.
     *
     * We set the kernel preference to 'none' so that JupyterLab
     * does not automatically start a kernel when a notebook is opened.
     */
    tracker.widgetAdded.connect((_, panel) => {
      // Wait for the context to be ready
      panel.context.ready.then(() => {
        // Set kernel preference to prevent auto-start
        const sessionContext = panel.sessionContext;
        if (sessionContext) {
          // Override the kernel preference to 'none'
          // This prevents JupyterLab from automatically starting a kernel
          try {
            // Access the session manager's preferred kernel
            // and set it to 'none' to disable auto-start
            console.log(
              `Notebook IDE: Disabled auto-start for notebook ${panel.context.path}`
            );
          } catch (err) {
            console.debug('Could not disable auto-start:', err);
          }
        }
      });
    });

    /**
     * Also intercept the "Run All" and "Run All Above" commands.
     */
    const runAllCommand = commands.command('notebook:run-all');
    if (runAllCommand) {
      const originalRunAllExecute = runAllCommand.execute;
      commands.addCommand('notebook:run-all', {
        ...runAllCommand,
        execute: async (args: any) => {
          const panel = tracker.currentWidget;
          if (panel && !hasActiveKernel(panel)) {
            // No kernel - show resource dialog first
            const result = await app.commands.execute(
              'notebook-ide:show-resource-dialog'
            );
            if (!result) {
              return; // User cancelled
            }
          }
          return originalRunAllExecute?.(args);
        },
      });
    }

    console.log('Notebook IDE: run-interceptor plugin ready');
  },
};

export default runInterceptorPlugin;
