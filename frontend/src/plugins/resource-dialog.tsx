/**
 * Resource dialog plugin.
 *
 * Controls the resource configuration dialog that appears when a user
 * clicks "Run Cell" without an active kernel. Shows the ResourceConfigPanel
 * widget and handles the allocation flow including progress display.
 */

import {
  JupyterFrontEnd,
  JupyterFrontEndPlugin,
} from '@jupyterlab/application';
import { INotebookTracker, NotebookPanel } from '@jupyterlab/notebook';
import { Dialog, ReactWidget, showDialog, showErrorMessage } from '@jupyterlab/apputils';
import { ISettingRegistry } from '@jupyterlab/settingregistry';
import * as React from 'react';
import { BackendClient, IResourceSpec, IAllocateResponse } from '../api/backend-client';
import { ResourceConfigPanel } from '../widgets/ResourceConfigPanel';
import { ProgressIndicator } from '../widgets/ProgressIndicator';
import { getLastUsedSpec, updateAllocationMetadata } from './metadata-persist';

/**
 * Resource dialog plugin.
 *
 * Provides the `notebook-ide:show-resource-dialog` command that opens
 * a dialog with resource configuration options. On allocation, it shows
 * a progress dialog and then connects the kernel to the notebook.
 */
export const resourceDialogPlugin: JupyterFrontEndPlugin<void> = {
  id: 'notebook-ide:resource-dialog',
  autoStart: true,
  requires: [INotebookTracker],
  optional: [ISettingRegistry],
  activate: (
    app: JupyterFrontEnd,
    tracker: INotebookTracker,
    settingRegistry: ISettingRegistry | null
  ) => {
    console.log('Notebook IDE: resource-dialog plugin activated');

    const client = new BackendClient();

    /**
     * Show the resource configuration dialog.
     */
    async function showResourceDialog(
      notebookPanel: NotebookPanel
    ): Promise<IAllocateResponse | null> {
      // Load resource specs from backend
      let specs: IResourceSpec[] = [];
      try {
        specs = await client.getResourceSpecs();
      } catch (err) {
        showErrorMessage(
          'Failed to Load Resource Specs',
          `Could not load resource specifications from the server.\n\nError: ${err}`
        );
        return null;
      }

      if (specs.length === 0) {
        showErrorMessage(
          'No Resource Specs Available',
          'The server has no resource specifications configured.'
        );
        return null;
      }

      // Get last-used spec from metadata
      const lastSpec = getLastUsedSpec(notebookPanel);

      // Get default spec from settings
      let defaultSpec = 'small';
      if (settingRegistry) {
        const settings = await settingRegistry.load(resourceDialogPlugin.id);
        defaultSpec = settings.get('defaultResourceSpec').composite as string;
      }

      // Show resource config dialog
      const dialogResult = await showDialog({
        title: 'Allocate Kernel Resources',
        body: ReactWidget.create(
          <ResourceConfigPanelWrapper
            specs={specs}
            defaultSpec={lastSpec || defaultSpec}
            client={client}
            notebookPath={notebookPanel.context.path}
          />
        ),
        buttons: [], // Buttons are inside the React component
      });

      if (dialogResult.button.label === 'Allocated') {
        const response = (dialogResult.value as IAllocateResponse) || null;
        return response;
      }

      return null;
    }

    /**
     * Wrapper component that handles the allocation flow.
     */
    const ResourceConfigPanelWrapper: React.FC<{
      specs: IResourceSpec[];
      defaultSpec: string;
      client: BackendClient;
      notebookPath: string;
    }> = ({ specs, defaultSpec, client, notebookPath }) => {
      const [isLoading, setIsLoading] = React.useState(false);
      const [error, setError] = React.useState<string | null>(null);
      const [progressStep, setProgressStep] = React.useState(-1);
      const [progressMessage, setProgressMessage] = React.useState('');
      const [allocateResponse, setAllocateResponse] = React.useState<IAllocateResponse | null>(null);

      const handleAllocate = async (specName: string) => {
        setIsLoading(true);
        setError(null);
        setProgressStep(0);
        setProgressMessage('Starting allocation...');

        try {
          // Call the allocate API
          const response = await client.allocateKernel(specName, notebookPath);
          setAllocateResponse(response);
          setProgressStep(response.progress);
          setProgressMessage(response.progress_message);

          // If not immediately ready, poll for status
          if (response.progress < 5 && response.status !== 'Running') {
            setProgressMessage('Waiting for pod to be ready...');
            try {
              const finalStatus = await client.waitForKernelReady(response.kernel_id);
              setProgressStep(finalStatus.progress);
              setProgressMessage(finalStatus.progress_message);
            } catch (err) {
              setError(`Kernel allocation failed: ${err}`);
              setProgressStep(-1);
              setIsLoading(false);
              return;
            }
          }

          // Success - close dialog with the response
          setIsLoading(false);

          // Find and click the "Allocated" button to close the dialog
          // The dialog system will pick up the value
          setTimeout(() => {
            const buttons = document.querySelectorAll('.jp-Dialog-button');
            buttons.forEach((btn) => {
              if (btn.textContent === 'Close') {
                (btn as HTMLElement).click();
              }
            });
          }, 1000);
        } catch (err) {
          setError(`Allocation failed: ${err}`);
          setProgressStep(-1);
          setIsLoading(false);
        }
      };

      const handleCancel = () => {
        // Find and click the cancel button
        const buttons = document.querySelectorAll('.jp-Dialog-button');
        buttons.forEach((btn) => {
          if (btn.textContent === 'Cancel') {
            (btn as HTMLElement).click();
          }
        });
      };

      // Show progress view if allocating
      if (isLoading || (allocateResponse && progressStep >= 0 && progressStep < 5)) {
        return (
          <ProgressIndicator
            currentStep={progressStep}
            stepMessage={progressMessage}
            errorMessage={error}
            podName={allocateResponse?.pod_name}
            namespace={allocateResponse?.namespace}
          />
        );
      }

      // Show error and allow retry
      if (error) {
        return (
          <div>
            <ResourceConfigPanel
              specs={specs}
              defaultSpec={defaultSpec}
              onAllocate={handleAllocate}
              onCancel={handleCancel}
              isLoading={isLoading}
              error={error}
            />
          </div>
        );
      }

      return (
        <ResourceConfigPanel
          specs={specs}
          defaultSpec={defaultSpec}
          onAllocate={handleAllocate}
          onCancel={handleCancel}
          isLoading={isLoading}
          error={error}
        />
      );
    };

    // Register the command to show the resource dialog
    app.commands.addCommand('notebook-ide:show-resource-dialog', {
      label: 'Configure Kernel Resources',
      execute: async () => {
        const panel = tracker.currentWidget;
        if (!panel) {
          showErrorMessage(
            'No Notebook Open',
            'Please open a notebook before allocating a kernel.'
          );
          return;
        }

        const response = await showResourceDialog(panel);
        if (response) {
          // Update notebook metadata with allocation info
          updateAllocationMetadata(
            panel,
            response.pod_name ? response.pod_name.split('-')[1] || 'unknown' : 'unknown',
            response.kernel_id,
            response.pod_name,
            response.namespace
          );

          // Trigger the run-cell command now that kernel is allocated
          app.commands.execute('notebook:run-cell').catch(() => {});
        }
      },
    });

    // Resource config command (opens settings)
    app.commands.addCommand('notebook-ide:resource-config', {
      label: 'Resource Configuration',
      execute: () => {
        app.commands.execute('settingeditor:open', {
          query: 'Notebook IDE',
        });
      },
    });
  },
};

export default resourceDialogPlugin;
