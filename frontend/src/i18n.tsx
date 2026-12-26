import React, { createContext, useContext, useMemo } from 'react';

export type Language = 'en' | 'it';

type TranslationEntry = { en: string; it: string };

const translations: Record<string, TranslationEntry> = {
  // App / workspace
  'app.settings': { en: 'Settings', it: 'Impostazioni' },
  'app.back_projects': { en: '← Projects', it: '← Progetti' },
  'app.landing_load_error': {
    en: 'Error loading data from the backend.',
    it: 'Errore nel caricamento dei dati dal backend.',
  },

  // Landing page
  'landing.subtitle': {
    en: 'Local web IDE powered by AI agents',
    it: 'IDE web locale potenziato da agenti IA',
  },
  'landing.projects_title': { en: 'Your projects', it: 'I tuoi progetti' },
  'landing.version_title': {
    en: 'Version read from the DB: it advances on every granted consent and every git commit',
    it: 'Versione letta dal DB: avanza ad ogni consenso concesso e ad ogni git commit',
  },
  'landing.refresh': { en: '↻ Refresh', it: '↻ Aggiorna' },
  'landing.refreshing': { en: 'Refreshing...', it: 'Aggiornamento...' },
  'landing.empty_title': { en: 'No projects registered.', it: 'Nessun progetto registrato.' },
  'landing.empty_hint': {
    en: 'Create a new project to get started.',
    it: 'Crea un nuovo progetto per iniziare a lavorare.',
  },
  'landing.consent_active': { en: 'Access active', it: 'Accesso attivo' },
  'landing.consent_required': { en: 'Consent required', it: 'Consenso richiesto' },
  'landing.open_project_title': {
    en: 'Reopen and edit project',
    it: 'Riapri e modifica progetto',
  },
  'landing.delete_project_title': { en: 'Delete project', it: 'Elimina progetto' },
  'landing.open_project_aria': { en: 'Open {name}', it: 'Apri {name}' },
  'landing.delete_project_aria': { en: 'Delete {name}', it: 'Elimina {name}' },
  'landing.consent_title': { en: 'Consent required', it: 'Consenso richiesto' },
  'landing.consent_intro': {
    en: 'The project {name} will use the folder:',
    it: 'Il progetto {name} utilizzerà la cartella:',
  },
  'landing.consent_text': {
    en: 'By granting consent you authorise LocalForge to read and write files in this folder.',
    it: 'Concedendo il consenso autorizzi LocalForge a leggere e scrivere i file in questa cartella.',
  },
  'landing.consent_error': {
    en: 'Error while granting consent.',
    it: 'Errore durante la concessione del consenso.',
  },
  'landing.cancel': { en: 'Cancel', it: 'Annulla' },
  'landing.wait': { en: 'Please wait...', it: 'Attendere...' },
  'landing.accept_consent': { en: 'Accept consent and open', it: 'Accetta Consenso e Apri' },
  'landing.delete_title': { en: 'Delete project', it: 'Elimina progetto' },
  'landing.delete_question': {
    en: 'Do you want to remove the project {name} from the list?',
    it: "Vuoi eliminare il progetto {name} dall'elenco?",
  },
  'landing.delete_checkbox': {
    en: 'I also consent to permanently deleting all files and the project folder on disk.',
    it: 'Acconsento a eliminare definitivamente anche tutti i file e la cartella su disco.',
  },
  'landing.delete_warning': {
    en: '⚠️ Irreversible operation: the folder contents will be permanently deleted.',
    it: '⚠️ Operazione irreversibile: il contenuto della cartella verrà cancellato definitivamente.',
  },
  'landing.delete_no_files': {
    en: 'Files on disk will not be modified.',
    it: 'I file su disco non verranno modificati.',
  },
  'landing.delete_error': {
    en: 'Error while deleting the project.',
    it: 'Errore durante la eliminazione del progetto.',
  },
  'landing.deleting': { en: 'Deleting...', it: 'Eliminazione...' },
  'landing.delete_project_files': { en: 'Delete project and files', it: 'Elimina progetto e file' },
  'landing.remove_from_list': { en: 'Remove from list', it: "Rimuovi dall'elenco" },

  // Project initializer
  'init.title': { en: 'New project', it: 'Nuovo progetto' },
  'init.name': { en: 'Project name', it: 'Nome progetto' },
  'init.name_placeholder': { en: 'e.g. MyApp', it: 'Es. MyApp' },
  'init.path': { en: 'Working folder on disk', it: 'Cartella di lavoro su disco' },
  'init.path_placeholder': { en: 'e.g. C:\\Projects\\MyApp', it: 'Es. C:\\Progetti\\MyApp' },
  'init.path_hint': {
    en: 'Absolute path of the folder that will contain all project files. It will be created if it does not exist.',
    it: 'Percorso assoluto della cartella che conterrà tutti i file del progetto. Se non esiste, verrà creata.',
  },
  'init.browse_btn': { en: '📂 Browse', it: '📂 Sfoglia' },
  'init.creating': { en: 'Creating...', it: 'Creazione...' },
  'init.create': { en: 'Create project', it: 'Crea Progetto' },
  'init.error_name': { en: 'Enter a project name.', it: 'Inserisci un nome per il progetto.' },
  'init.error_path': {
    en: 'Enter the folder on disk where the project files will be stored.',
    it: 'Inserisci la cartella su disco dove risiederanno i file del progetto.',
  },
  'init.error_create': {
    en: 'Error while creating the project.',
    it: 'Errore nella creazione del progetto.',
  },

  // Directory tree
  'tree.empty': {
    en: 'No folders or files in the project.',
    it: 'Nessuna cartella o file nel progetto.',
  },
  'tree.folder_title': { en: 'Folder: {path}', it: 'Cartella: {path}' },
  'tree.file_title': { en: 'File: {path}', it: 'File: {path}' },
  'tree.attach': { en: 'Attach to Chat', it: 'Allega alla Chat' },
  'tree.detach': { en: 'Remove attachment', it: 'Rimuovi Allegato' },
  'tree.attach_title': { en: "Attach '{path}' to Chat", it: "Allega '{path}' alla Chat" },
  'tree.detach_title': {
    en: "Remove '{path}' from Chat attachments",
    it: "Rimuovi '{path}' dagli allegati della Chat",
  },

  // File browser
  'fb.title': { en: 'File Browser', it: 'File Browser' },
  'fb.loading': { en: 'Loading...', it: 'Caricamento...' },
  'fb.refresh': { en: '↻ Refresh', it: '↻ Aggiorna' },
  'fb.search_placeholder': {
    en: 'Search by file name or content...',
    it: 'Cerca per nome file o nel contenuto...',
  },
  'fb.search_aria': { en: 'Search in project', it: 'Cerca nel progetto' },
  'fb.searching': { en: 'Searching...', it: 'Ricerca...' },
  'fb.search_btn': { en: 'Search', it: 'Cerca' },
  'fb.search_min': {
    en: 'Enter at least 2 characters to search.',
    it: 'Inserisci almeno 2 caratteri per cercare.',
  },
  'fb.search_empty': {
    en: 'No results for “{query}”.',
    it: 'Nessun risultato per “{query}”.',
  },
  'fb.file_matches': { en: 'Matching files ({count})', it: 'File corrispondenti ({count})' },
  'fb.content_matches': {
    en: 'Content results ({count})',
    it: 'Risultati nel contenuto ({count})',
  },
  'fb.search_error': {
    en: 'Error while searching the project.',
    it: 'Errore durante la ricerca nel progetto.',
  },
  'fb.history_title': { en: 'Change history', it: 'Cronologia modifiche' },
  'fb.history_loading': { en: 'Loading history...', it: 'Caricamento cronologia...' },
  'fb.history_empty': {
    en: 'No changes recorded for this project.',
    it: 'Nessuna modifica registrata per questo progetto.',
  },
  'fb.history_error': {
    en: 'Error while loading history.',
    it: 'Errore nel caricamento della cronologia.',
  },
  'fb.history_created': { en: 'File created', it: 'File creato' },
  'fb.history_modified': { en: 'File modified', it: 'File modificato' },
  'fb.history_deleted': { en: 'File deleted', it: 'File eliminato' },
  'fb.history_restored': { en: 'Version restored', it: 'Versione ripristinata' },
  'fb.history_renamed': { en: 'File renamed', it: 'File rinominato' },
  'fb.history_folder_created': { en: 'Folder created', it: 'Cartella creata' },
  'fb.history_folder_renamed': { en: 'Folder renamed', it: 'Cartella rinominata' },
  'fb.history_folder_deleted': { en: 'Folder deleted', it: 'Cartella eliminata' },
  'fb.history_change': { en: 'Change', it: 'Modifica' },
  'fb.source_agent': { en: 'Agent', it: 'Agente' },
  'fb.source_editor': { en: 'Editor', it: 'Editor' },
  'fb.source_upload': { en: 'Upload', it: 'Upload' },
  'fb.source_folder': { en: 'Folder', it: 'Cartella' },
  'fb.source_ui': { en: 'UI', it: 'UI' },
  'fb.source_restore': { en: 'Restore', it: 'Ripristino' },
  'fb.source_app': { en: 'App', it: 'App' },
  'fb.restore_btn': { en: '↺ Restore', it: '↺ Ripristina' },
  'fb.restore_title': {
    en: 'Restore the state before this change',
    it: 'Ripristina lo stato precedente a questa modifica',
  },
  'fb.file_label': { en: 'File:', it: 'File:' },
  'fb.unsaved': { en: '● Unsaved', it: '● Non salvato' },
  'fb.unsaved_title': {
    en: 'Changes not yet saved to disk',
    it: 'Modifiche non ancora salvate su disco',
  },
  'fb.saved': { en: '✓ Saved', it: '✓ Salvato' },
  'fb.paste_clipboard': { en: 'Paste from Clipboard', it: 'Incolla da Clipboard' },
  'fb.search_in_file': { en: 'Search in file', it: 'Cerca nel file' },
  'fb.saving': { en: 'Saving...', it: 'Salvataggio...' },
  'fb.save': { en: 'Save Changes', it: 'Salva Modifiche' },
  'fb.rename': { en: 'Rename', it: 'Rinomina' },
  'fb.delete': { en: 'Delete', it: 'Elimina' },
  'fb.editor_hint': {
    en: 'Ctrl+S saves · Ctrl+F opens in-file search · syntax highlighting and line numbers active',
    it: 'Ctrl+S salva · Ctrl+F apre la ricerca nel file · evidenziazione sintassi e numeri di riga attivi',
  },
  'fb.tree_title': { en: 'Directory tree', it: 'Albero directory' },
  'fb.new_file': { en: '+ New file', it: '+ Nuovo file' },
  'fb.new_folder': { en: '+ New folder', it: '+ Nuova cartella' },
  'fb.selected_folder': { en: 'Selected folder', it: 'Cartella selezionata' },
  'fb.tree_loading': { en: 'Loading tree...', it: 'Caricamento albero...' },
  'fb.tree_error': {
    en: 'Error while loading the directory tree.',
    it: "Errore nel caricamento dell'albero directory.",
  },
  'fb.read_error': { en: 'Error reading the file.', it: 'Errore nella lettura del file.' },
  'fb.save_error': { en: 'Error saving the file.', it: 'Errore nel salvataggio del file.' },
  'fb.save_ok': { en: 'File saved successfully.', it: 'File salvato con successo.' },
  'fb.clipboard_empty': {
    en: 'The clipboard is empty or permission was denied.',
    it: 'La clipboard è vuota oppure il permesso è stato negato.',
  },
  'fb.clipboard_paste_done': {
    en: 'Text pasted from clipboard ({count} characters). Remember to save.',
    it: 'Testo incollato dalla clipboard ({count} caratteri). Ricorda di salvare.',
  },
  'fb.clipboard_read_error': {
    en: 'Unable to read clipboard: {message}',
    it: 'Impossibile leggere la clipboard: {message}',
  },
  'fb.clipboard_read_error_generic': {
    en: 'Unable to read clipboard.',
    it: 'Impossibile leggere la clipboard.',
  },
  'fb.create_destination': { en: 'Destination:', it: 'Destinazione:' },
  'fb.project_root': { en: 'project root', it: 'radice del progetto' },
  'fb.name': { en: 'Name', it: 'Nome' },
  'fb.file_placeholder': { en: 'e.g. index.html', it: 'es. index.html' },
  'fb.folder_placeholder': { en: 'e.g. src', it: 'es. src' },
  'fb.new_file_hint': {
    en: 'The file will be created empty and opened in the editor.',
    it: "Il file verrà creato vuoto e aperto nell'editor.",
  },
  'fb.new_folder_hint': {
    en: 'The folder will be created empty; you can add files to it right away.',
    it: 'La cartella verrà creata vuota; potrai aggiungerci file subito dopo.',
  },
  'fb.enter_name': { en: 'Enter a name.', it: 'Inserisci un nome.' },
  'fb.name_invalid': {
    en: 'The name cannot contain / or \\.',
    it: 'Il nome non può contenere / o \\.',
  },
  'fb.creating': { en: 'Creating...', it: 'Creazione...' },
  'fb.create': { en: 'Create', it: 'Crea' },
  'fb.error_create_file': {
    en: 'Error while creating the file.',
    it: 'Errore nella creazione del file.',
  },
  'fb.error_create_folder': {
    en: 'Error while creating the folder.',
    it: 'Errore nella creazione della cartella.',
  },
  'fb.file_created': { en: "File '{path}' created.", it: "File '{path}' creato." },
  'fb.folder_created': { en: "Folder '{path}' created.", it: "Cartella '{path}' creata." },
  'fb.selected_folder_colon': { en: 'Selected folder:', it: 'Cartella selezionata:' },
  'fb.new_name': { en: 'New name', it: 'Nuovo nome' },
  'fb.new_folder_name_placeholder': {
    en: 'New folder name',
    it: 'Nuovo nome cartella',
  },
  'fb.rename_folder_hint': {
    en: 'The folder will keep all its files and subfolders.',
    it: 'La cartella manterrà tutti i file e le sottocartelle contenuti.',
  },
  'fb.enter_folder_name': {
    en: 'Enter the new folder name.',
    it: 'Inserisci il nuovo nome della cartella.',
  },
  'fb.renaming': { en: 'Renaming...', it: 'Rinomina...' },
  'fb.confirm_rename': { en: 'Confirm rename', it: 'Conferma rinomina' },
  'fb.rename_folder_error': {
    en: 'Error while renaming the folder.',
    it: 'Errore nella rinomina della cartella.',
  },
  'fb.renamed_folder': { en: "Folder renamed to '{path}'.", it: "Cartella rinominata in '{path}'." },
  'fb.delete_folder': { en: 'Delete folder', it: 'Elimina cartella' },
  'fb.delete_folder_q_before': {
    en: 'Do you want to permanently delete the folder',
    it: 'Vuoi eliminare definitivamente la cartella',
  },
  'fb.delete_folder_q_after': { en: 'and all its contents?', it: 'e tutto il suo contenuto?' },
  'fb.delete_folder_warning': {
    en: '⚠️ Irreversible operation on disk: all files and subfolders will be deleted. A snapshot will be kept for restoring from history.',
    it: '⚠️ Operazione irreversibile sul disco: tutti i file e le sottocartelle verranno eliminati. Uno snapshot verrà conservato per il ripristino dalla cronologia.',
  },
  'fb.delete_folder_confirm': {
    en: 'I confirm I want to delete this folder and all files inside it.',
    it: 'Confermo di voler eliminare questa cartella e tutti i file contenuti.',
  },
  'fb.deleting': { en: 'Deleting...', it: 'Eliminazione...' },
  'fb.delete_folder_btn': { en: 'Delete folder', it: 'Elimina cartella' },
  'fb.deleted_folder': { en: "Folder '{path}' deleted.", it: "Cartella '{path}' eliminata." },
  'fb.delete_folder_error': {
    en: 'Error while deleting the folder.',
    it: "Errore durante l'eliminazione della cartella.",
  },
  'fb.rename_file': { en: 'Rename file', it: 'Rinomina file' },
  'fb.selected_file_colon': { en: 'Selected file:', it: 'File selezionato:' },
  'fb.new_file_name_placeholder': { en: 'New file name', it: 'Nuovo nome file' },
  'fb.rename_file_hint': {
    en: 'The file will stay in the same folder.',
    it: 'Il file resterà nella stessa cartella.',
  },
  'fb.enter_file_name': { en: 'Enter the new file name.', it: 'Inserisci il nuovo nome del file.' },
  'fb.rename_file_error': {
    en: 'Error while renaming the file.',
    it: 'Errore nella rinomina del file.',
  },
  'fb.renamed_file': { en: "File renamed to '{path}'.", it: "File rinominato in '{path}'." },
  'fb.delete_file': { en: 'Delete file', it: 'Elimina file' },
  'fb.delete_file_q_before': { en: 'Do you want to delete the file', it: 'Vuoi eliminare il file' },
  'fb.delete_file_warning': {
    en: 'The file will be removed from disk; you can restore it from the change history.',
    it: 'Il file verrà rimosso dal disco; potrai ripristinarlo dalla cronologia modifiche.',
  },
  'fb.delete_file_confirm': {
    en: 'I confirm I want to delete this file.',
    it: 'Confermo di voler eliminare questo file.',
  },
  'fb.delete_file_btn': { en: 'Delete file', it: 'Elimina file' },
  'fb.deleted_file': { en: "File '{path}' deleted.", it: "File '{path}' eliminato." },
  'fb.delete_file_error': {
    en: 'Error while deleting the file.',
    it: "Errore durante l'eliminazione del file.",
  },
  'fb.restore_modal_title': { en: 'Restore change', it: 'Ripristina modifica' },
  'fb.restore_selected_event': { en: 'Selected event:', it: 'Evento selezionato:' },
  'fb.restore_hint': {
    en: 'The state before this event will be restored (time {time}). The restore operation will also be recorded in history.',
    it: "Verrà ripristinato lo stato precedente a questo evento (orario {time}). L'operazione di ripristino verrà a sua volta registrata in cronologia.",
  },
  'fb.restoring': { en: 'Restoring...', it: 'Ripristino...' },
  'fb.confirm_restore': { en: 'Confirm restore', it: 'Conferma ripristino' },
  'fb.restored_ok': { en: 'Version restored.', it: 'Versione ripristinata.' },
  'fb.restore_error': { en: 'Error while restoring.', it: 'Errore durante il ripristino.' },

  // Chat
  'chat.title': { en: 'Chat with Agent', it: 'Chat con Agent' },
  'chat.placeholder': {
    en: 'Enter prompt... (Shift+Enter to send)',
    it: 'Inserisci prompt... (Shift+Enter per inviare)',
  },
  'chat.wait': { en: 'Please wait...', it: 'Attendere...' },
  'chat.send': { en: 'Send', it: 'Invia' },
  'chat.paste': { en: 'Paste', it: 'Incolla' },
  'chat.copy': { en: 'Copy', it: 'Copia' },
  'chat.copy_title': {
    en: 'Copy chat contents to clipboard',
    it: 'Copia il contenuto della chat negli appunti',
  },
  'chat.model': { en: 'Model:', it: 'Modello:' },
  'chat.models_loading': { en: 'Loading models...', it: 'Caricamento modelli...' },
  'chat.no_models': { en: 'No models available', it: 'Nessun modello disponibile' },
  'chat.models_load_error': {
    en: 'Error loading models.',
    it: 'Errore nel caricamento dei modelli.',
  },
  'chat.cloud_privacy_title': {
    en: 'Cloud AI selected — data will be sent over the internet',
    it: 'AI cloud selezionata — i dati verranno inviati su internet',
  },
  'chat.cloud_privacy_warning': {
    en: 'Privacy warning: prompts, attachments and project content sent to this model are transmitted over the internet to the external provider, outside LocalForge local privacy protection. Do not send sensitive or confidential data.',
    it: 'Avviso privacy: prompt, allegati e contenuti di progetto inviati a questo modello vengono trasmessi via internet al provider esterno, al di fuori della tutela locale di LocalForge. Non inviare dati sensibili o riservati.',
  },
  'chat.pending_title': {
    en: 'Actions awaiting approval',
    it: 'Azioni in attesa di approvazione',
  },
  'chat.approve': { en: 'Approve', it: 'Approva' },
  'chat.reject': { en: 'Reject', it: 'Rifiuta' },
  'chat.pending_loading_error': {
    en: 'Error loading pending actions.',
    it: 'Errore nel caricamento delle azioni in attesa.',
  },
  'chat.loading_reply': { en: '🤖 Agent is responding...', it: '🤖 Agente sta rispondendo...' },
  'chat.streaming': {
    en: 'Streaming (text only)',
    it: 'Streaming (solo testo)',
  },
  'chat.streaming_hint': {
    en: 'Live token streaming via SSE without file tools; turn off to run the full agent tool loop.',
    it: 'Streaming token in tempo reale via SSE senza tool file; disattiva per eseguire il ciclo completo degli tool dell’agente.',
  },
  'chat.stream_metrics': {
    en: '⚡ {tps} tok/s · {elapsed} ms · {chunks} chunks',
    it: '⚡ {tps} tok/s · {elapsed} ms · {chunks} chunk',
  },
  'chat.stream_error': {
    en: 'Streaming error: {message}',
    it: 'Errore streaming: {message}',
  },
  'chat.empty': {
    en: 'No messages. Write a prompt to get started.',
    it: 'Nessun messaggio. Scrivi un prompt per iniziare.',
  },
  'chat.copy_feedback_ok': { en: 'Chat copied to clipboard.', it: 'Chat copiata negli appunti.' },
  'chat.copy_feedback_err': {
    en: 'Unable to copy chat: {message}',
    it: 'Impossibile copiare la chat: {message}',
  },
  'chat.copy_feedback_err_generic': {
    en: 'Unable to copy chat.',
    it: 'Impossibile copiare la chat.',
  },
  'chat.error_chat': { en: 'Error during chat.', it: 'Errore durante la chat.' },
  'chat.error_clipboard': {
    en: 'Error sending clipboard content.',
    it: "Errore durante l'invio della clipboard.",
  },
  'chat.pending_executed': { en: 'Action executed.', it: 'Azione eseguita.' },
  'chat.pending_approved': {
    en: 'Approved: {summary} — {message}',
    it: 'Approvata: {summary} — {message}',
  },
  'chat.pending_failed': {
    en: 'Execution failed: {message}',
    it: 'Esecuzione fallita: {message}',
  },
  'chat.pending_rejected': {
    en: 'Action rejected: {summary}',
    it: 'Azione rifiutata: {summary}',
  },
  'chat.pending_approve_error': {
    en: 'Error while approving the action.',
    it: "Errore durante l'approvazione dell'azione.",
  },
  'chat.pending_reject_error': {
    en: 'Error while rejecting the action.',
    it: "Errore durante il rifiuto dell'azione.",
  },
  'chat.pending_badge': {
    en: ' (awaiting approval)',
    it: ' (in attesa di approvazione)',
  },
  'chat.sender_you': { en: 'You', it: 'Tu' },
  'chat.sender_clipboard': { en: 'Clipboard', it: 'Clipboard' },
  'chat.copy_state_pending': { en: 'pending', it: 'in attesa' },
  'chat.copy_state_ok': { en: 'ok', it: 'ok' },
  'chat.copy_state_error': { en: 'error', it: 'errore' },

  // Project settings (workspace)
  'project_settings.title': { en: 'Project settings', it: 'Impostazioni progetto' },
  'project_settings.subtitle': {
    en: 'These settings apply only to this project.',
    it: 'Queste impostazioni valgono solo per questo progetto.',
  },
  'project_settings.close': { en: 'Close', it: 'Chiudi' },
  'project_settings.name_section': { en: 'Project name', it: 'Nome progetto' },
  'project_settings.name_label': { en: 'Displayed name', it: 'Nome visualizzato' },
  'project_settings.name_required': {
    en: 'Project name cannot be empty.',
    it: 'Il nome del progetto non può essere vuoto.',
  },
  'project_settings.path_section': { en: 'Project path', it: 'Percorso progetto' },
  'project_settings.path_label': {
    en: 'Working folder on disk',
    it: 'Cartella di lavoro su disco',
  },
  'project_settings.path_hint': {
    en: 'Changing the path does not move existing files: LocalForge will start using the selected folder as the project root.',
    it: 'Cambiare il percorso non sposta i file esistenti: LocalForge inizierà a usare la cartella scelta come radice del progetto.',
  },
  'project_settings.browse_btn': { en: '📂 Browse', it: '📂 Sfoglia' },
  'project_settings.inspect_btn': { en: '🔍 Analyze folder', it: '🔍 Analizza cartella' },
  'project_settings.inspecting': { en: 'Analyzing...', it: 'Analisi...' },
  'project_settings.inspect_required': {
    en: 'Analyze the new path before saving.',
    it: 'Analizza il nuovo percorso prima di salvare.',
  },
  'project_settings.inspect_error': {
    en: 'Error while analyzing the path.',
    it: "Errore durante l'analisi del percorso.",
  },
  'project_settings.save': {
    en: 'Save project settings',
    it: 'Salva impostazioni progetto',
  },
  'project_settings.saving': { en: 'Saving...', it: 'Salvataggio...' },
  'project_settings.saved': { en: 'Project settings saved.', it: 'Impostazioni progetto salvate.' },
  'project_settings.save_error': {
    en: 'Error saving project settings.',
    it: 'Errore nel salvataggio delle impostazioni progetto.',
  },
  'project_settings.cancel': { en: 'Cancel', it: 'Annulla' },
  'project_settings.path_not_exists': {
    en: 'The folder does not exist yet. It will be created when you save.',
    it: 'La cartella non esiste ancora. Verrà creata al salvataggio.',
  },
  'project_settings.path_not_dir': {
    en: 'The path exists but is not a folder.',
    it: 'Il percorso esiste ma non è una cartella.',
  },
  'project_settings.path_empty': {
    en: 'The folder exists and is empty.',
    it: 'La cartella esiste ed è vuota.',
  },
  'project_settings.path_existing_title': {
    en: '⚠️ The folder already contains files',
    it: '⚠️ La cartella contiene già file',
  },
  'project_settings.path_existing_summary': {
    en: '{files} files and {folders} subfolders found. Existing files will not be deleted or moved; LocalForge will operate on this folder.',
    it: '{files} file e {folders} sottocartelle trovati. I file esistenti non verranno eliminati né spostati; LocalForge opererà su questa cartella.',
  },
  'project_settings.entries_title': { en: 'Top-level contents', it: 'Contenuto principale' },
  'project_settings.entries_truncated': {
    en: '…and more entries',
    it: '…e altre voci',
  },
  'project_settings.markdown_title': {
    en: 'Markdown files found (existing project description)',
    it: 'File Markdown trovati (descrizione del progetto esistente)',
  },
  'project_settings.markdown_none': {
    en: 'No Markdown (.md) files found in the folder.',
    it: 'Nessun file Markdown (.md) trovato nella cartella.',
  },
  'project_settings.markdown_truncated': {
    en: 'Only the first 10 Markdown files are shown.',
    it: 'Sono mostrati solo i primi 10 file Markdown.',
  },
  'project_settings.markdown_chars': {
    en: '{count} bytes',
    it: '{count} byte',
  },
  'project_settings.markdown_content_truncated': {
    en: 'Content truncated (file too long).',
    it: 'Contenuto troncato (file troppo lungo).',
  },
  'project_settings.confirm_existing': {
    en: 'I have read the contents of the existing folder and confirm I want to use this path for the project.',
    it: 'Ho letto il contenuto della cartella esistente e confermo di voler usare questo percorso per il progetto.',
  },
  'project_settings.confirm_required': {
    en: 'Confirm the use of the existing folder before saving.',
    it: "Conferma l'uso della cartella esistente prima di salvare.",
  },
  'project_settings.resolved_path': {
    en: 'Resolved path: {path}',
    it: 'Percorso risolto: {path}',
  },
  'project_settings.path_required': {
    en: 'Enter a folder path.',
    it: 'Inserisci un percorso per la cartella.',
  },
  'project_settings.review_before_save': {
    en: 'Review the folder analysis, then click Save again to confirm.',
    it: "Controlla l'analisi della cartella, poi clicca di nuovo Salva per confermare.",
  },

  // Settings
  'settings.title': { en: 'Settings', it: 'Impostazioni' },
  'settings.close': { en: 'Close', it: 'Chiudi' },
  'settings.language_section': { en: 'Language', it: 'Lingua' },
  'settings.language_label': { en: 'Interface language', it: "Lingua dell'interfaccia" },
  'settings.lang_en': { en: 'English (default)', it: 'Inglese (predefinito)' },
  'settings.lang_it': { en: 'Italian', it: 'Italiano' },
  'settings.default_ai_section': { en: 'Default local AI', it: 'AI locale di default' },
  'settings.default_ai_label': {
    en: 'Local AI used by default in Chat',
    it: 'AI locale usata di default nella Chat',
  },
  'settings.default_ai_auto': {
    en: 'Automatic (first available)',
    it: 'Automatica (primo modello disponibile)',
  },
  'settings.default_ai_hint': {
    en: 'Chat will preselect this model. You can still change it for each session.',
    it: 'La Chat preselezionerà questo modello. Potrai comunque cambiarlo in ogni sessione.',
  },
  'settings.loading': { en: 'Loading settings...', it: 'Caricamento impostazioni...' },
  'settings.models_loading': { en: 'Loading local models...', it: 'Caricamento modelli locali...' },
  'settings.models_unavailable': {
    en: '{engine} not available: {error}',
    it: '{engine} non disponibile: {error}',
  },
  'settings.cloud_section': { en: 'Cloud AIs with API', it: 'AI in cloud con API' },
  'settings.cloud_desc': {
    en: 'Add cloud AI providers with an API key. Active providers appear in the Chat model selector.',
    it: 'Aggiungi provider AI cloud con chiave API. I provider attivi compaiono nella scelta del modello in Chat.',
  },
  'settings.cloud_empty': {
    en: 'No cloud AI configured yet.',
    it: 'Nessuna AI cloud configurata.',
  },
  'settings.cloud_add': { en: '+ Add cloud AI', it: '+ Aggiungi AI cloud' },
  'settings.cloud_edit': { en: 'Edit', it: 'Modifica' },
  'settings.cloud_delete': { en: 'Delete', it: 'Elimina' },
  'settings.cloud_enabled': { en: 'Active', it: 'Attiva' },
  'settings.cloud_disabled': { en: 'Disabled', it: 'Disattivata' },
  'settings.cloud_name': { en: 'Name', it: 'Nome' },
  'settings.cloud_name_ph': { en: 'e.g. OpenAI Production', it: 'es. OpenAI Produzione' },
  'settings.cloud_model': { en: 'Model', it: 'Modello' },
  'settings.cloud_model_ph': { en: 'e.g. gpt-4.1-mini', it: 'es. gpt-4.1-mini' },
  'settings.cloud_provider': { en: 'Provider type', it: 'Tipo provider' },
  'settings.cloud_provider_openai': {
    en: 'OpenAI-compatible API',
    it: 'API compatibile OpenAI',
  },
  'settings.cloud_base_url': {
    en: 'API endpoint (OpenAI-compatible)',
    it: 'Endpoint API (compatibile OpenAI)',
  },
  'settings.cloud_base_url_ph': {
    en: 'e.g. https://api.openai.com/v1',
    it: 'es. https://api.openai.com/v1',
  },
  'settings.cloud_base_url_hint': {
    en: 'Base URL or full /chat/completions endpoint.',
    it: 'URL base oppure endpoint completo /chat/completions.',
  },
  'settings.cloud_api_key': { en: 'API key', it: 'Chiave API' },
  'settings.cloud_api_key_keep': {
    en: 'Leave blank to keep the current key',
    it: 'Lascia vuoto per mantenere la chiave attuale',
  },
  'settings.cloud_key_saved': { en: 'Saved key: {masked}', it: 'Chiave salvata: {masked}' },
  'settings.cloud_save': { en: 'Save cloud AI', it: 'Salva AI cloud' },
  'settings.cloud_update': { en: 'Update cloud AI', it: 'Aggiorna AI cloud' },
  'settings.cloud_cancel': { en: 'Cancel', it: 'Annulla' },
  'settings.cloud_saving': { en: 'Saving...', it: 'Salvataggio...' },
  'settings.cloud_confirm_delete': {
    en: "Delete cloud AI '{name}'?",
    it: "Eliminare l'AI cloud '{name}'?",
  },
  'settings.cloud_err_required': {
    en: 'Name, model, endpoint and API key are required.',
    it: 'Nome, modello, endpoint e chiave API sono obbligatori.',
  },
  'settings.cloud_saved': { en: 'Cloud AI saved.', it: 'AI cloud salvata.' },
  'settings.cloud_deleted': { en: 'Cloud AI deleted.', it: 'AI cloud eliminata.' },
  'settings.cloud_edit_title': { en: 'Edit cloud AI', it: 'Modifica AI cloud' },
  'settings.cloud_add_title': { en: 'Add cloud AI', it: 'Aggiungi AI cloud' },
  'settings.save': { en: 'Save settings', it: 'Salva impostazioni' },
  'settings.saving': { en: 'Saving...', it: 'Salvataggio...' },
  'settings.saved': { en: 'Settings saved.', it: 'Impostazioni salvate.' },
  'settings.load_error': {
    en: 'Error loading settings.',
    it: 'Errore nel caricamento delle impostazioni.',
  },
  'settings.save_error': { en: 'Error saving settings.', it: 'Errore nel salvataggio delle impostazioni.' },
  'settings.cloud_error': {
    en: 'Error saving cloud AI.',
    it: 'Errore nel salvataggio dell\'AI cloud.',
  },
  'fb.cancel': { en: 'Cancel', it: 'Annulla' },
  'fb.rename_folder': { en: 'Rename folder', it: 'Rinomina cartella' },

  // Web folder browser
  'folder_browser.title': { en: 'Browse server folders', it: 'Sfoglia cartelle del server' },
  'folder_browser.subtitle': {
    en: 'Choose a folder within the server workspace root.',
    it: 'Scegli una cartella dentro la radice del workspace sul server.',
  },
  'folder_browser.root': { en: 'Root', it: 'Radice' },
  'folder_browser.up': { en: '↑ Up', it: '↑ Su' },
  'folder_browser.new_folder': { en: '＋ New folder', it: '＋ Nuova cartella' },
  'folder_browser.new_folder_name_ph': { en: 'Folder name', it: 'Nome cartella' },
  'folder_browser.create': { en: 'Create', it: 'Crea' },
  'folder_browser.cancel': { en: 'Cancel', it: 'Annulla' },
  'folder_browser.open': { en: 'Open', it: 'Apri' },
  'folder_browser.select_current': {
    en: 'Select this folder',
    it: 'Seleziona questa cartella',
  },
  'folder_browser.empty': { en: 'No subfolders here.', it: 'Nessuna sottocartella.' },
  'folder_browser.error': {
    en: 'Unable to load folders.',
    it: 'Impossibile caricare le cartelle.',
  },
  'folder_browser.current_hint': { en: 'Selected path', it: 'Percorso selezionato' },

  // Benchmark (P3)
  'benchmark.title': { en: 'Model benchmark', it: 'Benchmark modelli' },
  'benchmark.desc': {
    en: 'Measure latency and token throughput of local models on this hardware.',
    it: 'Misura latenza e throughput dei modelli locali su questo hardware.',
  },
  'benchmark.hardware_title': { en: 'Hardware profile', it: 'Profilo hardware' },
  'benchmark.hardware_loading': {
    en: 'Detecting hardware...',
    it: 'Rilevamento hardware...',
  },
  'benchmark.hardware_error': {
    en: 'Unable to detect hardware.',
    it: 'Impossibile rilevare l’hardware.',
  },
  'benchmark.cpu': { en: 'CPU', it: 'CPU' },
  'benchmark.cores': { en: 'Logical cores', it: 'Core logici' },
  'benchmark.memory': { en: 'RAM', it: 'RAM' },
  'benchmark.gpu': { en: 'GPU', it: 'GPU' },
  'benchmark.gpu_none': { en: 'Not detected', it: 'Non rilevata' },
  'benchmark.vram': { en: 'VRAM', it: 'VRAM' },
  'benchmark.select_model': { en: 'Model to test', it: 'Modello da testare' },
  'benchmark.prompt_label': { en: 'Test prompt', it: 'Prompt di prova' },
  'benchmark.prompt_placeholder': {
    en: 'Leave blank to use the standard comparison prompt',
    it: 'Lascia vuoto per usare il prompt standard di confronto',
  },
  'benchmark.max_tokens': { en: 'Max tokens', it: 'Token massimi' },
  'benchmark.run': { en: 'Run benchmark', it: 'Avvia benchmark' },
  'benchmark.running': { en: 'Running...', it: 'Esecuzione...' },
  'benchmark.model_required': {
    en: 'Select a local model first.',
    it: 'Seleziona prima un modello locale.',
  },
  'benchmark.run_error': { en: 'Benchmark failed.', it: 'Benchmark fallito.' },
  'benchmark.history_title': { en: 'Benchmark history', it: 'Storico benchmark' },
  'benchmark.history_empty': {
    en: 'No benchmark recorded yet.',
    it: 'Nessun benchmark registrato.',
  },
  'benchmark.clear': { en: 'Clear history', it: 'Cancella storico' },
  'benchmark.clearing': { en: 'Clearing...', it: 'Cancellazione...' },
  'benchmark.metrics_summary': {
    en: '{tps} tok/s ({source}) · {first} ms first token · {elapsed} ms total',
    it: '{tps} tok/s ({source}) · {first} ms primo token · {elapsed} ms totali',
  },
  'benchmark.source_provider': { en: 'provider', it: 'provider' },
  'benchmark.source_estimated': { en: 'estimated', it: 'stimato' },
  'benchmark.tps_na': { en: 'n/a', it: 'n/a' },

  // Sandbox CLI (P5)
  'sandbox.title': { en: 'Build & Run (Sandbox)', it: 'Compila ed Esegui (Sandbox)' },
  'sandbox.close': { en: 'Close', it: 'Chiudi' },
  'sandbox.desc': {
    en: 'Compile, test and run code inside the project folder. Every command requires explicit approval before execution.',
    it: 'Compila, testa ed esegui il codice dentro la cartella progetto. Ogni comando richiede approvazione esplicita prima dell’esecuzione.',
  },
  'sandbox.toolchains_title': { en: 'Available toolchains', it: 'Toolchain disponibili' },
  'sandbox.detected_title': { en: 'Detected in project', it: 'Rilevati nel progetto' },
  'sandbox.available': { en: 'Ready', it: 'Disponibile' },
  'sandbox.missing': { en: 'Not installed', it: 'Non installata' },
  'sandbox.language': { en: 'Language', it: 'Linguaggio' },
  'sandbox.action': { en: 'Action', it: 'Azione' },
  'sandbox.action_compile': { en: 'Compile / check', it: 'Compila / verifica' },
  'sandbox.action_run': { en: 'Run', it: 'Esegui' },
  'sandbox.action_test': { en: 'Test', it: 'Test' },
  'sandbox.file': { en: 'Project file', it: 'File del progetto' },
  'sandbox.timeout': { en: 'Timeout (s)', it: 'Timeout (s)' },
  'sandbox.propose': { en: 'Preview command', it: 'Anteprima comando' },
  'sandbox.proposing': { en: 'Preparing...', it: 'Preparazione...' },
  'sandbox.history_title': { en: 'Execution history', it: 'Storico esecuzioni' },
  'sandbox.history_empty': { en: 'No executions yet.', it: 'Nessuna esecuzione registrata.' },
  'sandbox.approve_run': { en: 'Approve & Debug', it: 'Approva e avvia debug' },
  'sandbox.approving': { en: 'Running...', it: 'Esecuzione...' },
  'sandbox.proposal_title': { en: 'Command awaiting approval', it: 'Comando in attesa di approvazione' },
  'sandbox.proposal_note': {
    en: 'Review the exact argv before executing. The process runs with a clean environment, confined working directory and output/timeout limits.',
    it: 'Verifica il comando esatto prima di eseguire. Il processo parte con ambiente pulito, cartella di lavoro confinata e limiti di output/tempo.',
  },
  'sandbox.blocked': { en: 'Command blocked', it: 'Comando bloccato' },
  'sandbox.load_error': { en: 'Unable to load sandbox data.', it: 'Impossibile caricare i dati della sandbox.' },
  'sandbox.no_file': { en: 'Select a file from the project.', it: 'Seleziona un file del progetto.' },
  'sandbox.exit_code': { en: 'Exit code', it: 'Codice uscita' },
  'sandbox.duration': { en: 'Duration', it: 'Durata' },
  'sandbox.output_title': { en: 'Sandbox output', it: 'Output sandbox' },
  'sandbox.stdout': { en: 'stdout', it: 'stdout' },
  'sandbox.stderr': { en: 'stderr', it: 'stderr' },
  'sandbox.no_output': {
    en: 'No output captured (stdout/stderr are empty).',
    it: 'Nessun output catturato (stdout/stderr vuoti).',
  },
  'sandbox.action_hint': {
    en: 'Compile only checks syntax; choose Run to execute the program and see its output.',
    it: 'Compila controlla solo la sintassi; scegli Esegui per eseguire il programma e vedere l’output.',
  },
  'sandbox.running_output': {
    en: 'Running... output is streamed live.',
    it: 'Esecuzione in corso... output trasmesso in tempo reale.',
  },
  'sandbox.waiting_output': {
    en: 'Waiting for output...',
    it: 'In attesa di output...',
  },
  'sandbox.python_project_env': {
    en: 'Python from the project venv (.venv or venv)',
    it: 'Python dal venv del progetto (.venv o venv)',
  },
  'sandbox.python_localforge_env': {
    en: 'Python from the LocalForge venv (no project .venv found)',
    it: 'Python dal venv di LocalForge (nessun .venv del progetto trovato)',
  },
  'sandbox.run_terminal': {
    en: 'Approve & Open terminal',
    it: 'Approva e apri terminale',
  },
  'sandbox.proposal_terminal_hint': {
    en: 'The terminal launches exactly the command shown above. Choose Action = Run to execute the program and type input()/stdin.',
    it: 'Il terminale lancia esattamente il comando mostrato sopra. Scegli Azione = Esegui per avviare il programma e digitare input()/stdin.',
  },
  'sandbox.proposal_modes_hint': {
    en: 'Approve & Debug runs the command above and shows output/errors here. Approve & Open terminal runs it interactively so you can type input()/stdin.',
    it: 'Approve & Debug esegue il comando sopra e mostra qui output/errori. Approve & Open terminal lo esegue in modo interattivo per digitare input()/stdin.',
  },
  'sandbox.terminal_title': {
    en: 'Interactive terminal',
    it: 'Terminale interattivo',
  },
  'sandbox.terminal_desc': {
    en: 'Type directly in the terminal and press Enter to send input to the running program (stdin / input()). Timeout and output limits still apply; Stop kills the process tree.',
    it: 'Scrivi direttamente nel terminale e premi Invio per inviare input al programma in esecuzione (stdin / input()). Timeout e limiti di output restano attivi; Interrompi termina l’albero di processi.',
  },
  'sandbox.terminal_connecting': {
    en: 'Opening session...',
    it: 'Apertura sessione...',
  },
  'sandbox.terminal_running': {
    en: 'Session running',
    it: 'Sessione in esecuzione',
  },
  'sandbox.terminal_stopping': {
    en: 'Stopping...',
    it: 'Interruzione...',
  },
  'sandbox.terminal_done': {
    en: 'Session ended',
    it: 'Sessione terminata',
  },
  'sandbox.terminal_closed': {
    en: 'Terminal connection closed',
    it: 'Connessione al terminale chiusa',
  },
  'sandbox.terminal_stop': {
    en: 'Stop',
    it: 'Interrompi',
  },
  'sandbox.terminal_close': {
    en: 'Close terminal',
    it: 'Chiudi terminale',
  },
  'sandbox.terminal_disconnected': {
    en: 'Terminal connection interrupted.',
    it: 'Connessione al terminale interrotta.',
  },
  'sandbox.terminal_connect_failed': {
    en: 'Unable to open the terminal. Make sure the backend is running and updated.',
    it: 'Impossibile aprire il terminale. Verifica che il backend sia avviato e aggiornato.',
  },
  'sandbox.compile_only_note': {
    en: 'Approve & Debug runs this syntax check and shows any errors. Approve & Open terminal runs the program (Run) interactively so you can type input()/stdin.',
    it: 'Approve & Debug esegue questo controllo di sintassi e mostra eventuali errori. Approve & Open terminal avvia il programma (Esegui) in modo interattivo per digitare input()/stdin.',
  },
  'sandbox.terminal_no_output': {
    en: 'Process ended with exit code {code} and no output. If you expected program output, check that the action is Run and not Compile.',
    it: 'Il processo è terminato con codice {code} senza output. Se ti aspettavi output dal programma, verifica che l’azione sia Esegui e non Compila.',
  },

  // Plugin system (P6)
  'plugins.title': { en: 'Custom Agent Plugins', it: 'Plugin Agente Personalizzati' },
  'plugins.desc': {
    en: 'Register declarative third-party agents (OpenAI- or Ollama-compatible endpoints). No code is loaded or executed; every manifest is validated before registration.',
    it: 'Registra agenti di terze parti dichiarativi (endpoint compatibili OpenAI o Ollama). Nessun codice viene caricato o eseguito: ogni manifest viene validato prima della registrazione.',
  },
  'plugins.add': { en: '+ Add plugin', it: '+ Aggiungi plugin' },
  'plugins.empty': { en: 'No plugins registered.', it: 'Nessun plugin registrato.' },
  'plugins.name': { en: 'Name', it: 'Nome' },
  'plugins.version': { en: 'Version', it: 'Versione' },
  'plugins.description': { en: 'Description', it: 'Descrizione' },
  'plugins.kind': { en: 'Protocol', it: 'Protocollo' },
  'plugins.base_url': { en: 'Endpoint URL', it: 'URL Endpoint' },
  'plugins.base_url_hint': {
    en: 'http(s)://host[:port]/v1 for OpenAI-compatible, or /api for Ollama-compatible',
    it: 'http(s)://host[:port]/v1 per OpenAI-compatible, oppure /api per Ollama-compatible',
  },
  'plugins.model': { en: 'Model', it: 'Modello' },
  'plugins.api_key': { en: 'API key (optional)', it: 'Chiave API (opzionale)' },
  'plugins.api_key_keep': {
    en: 'Leave blank to keep the saved key',
    it: 'Lascia vuoto per mantenere la chiave salvata',
  },
  'plugins.capabilities': { en: 'Capabilities', it: 'Capacità' },
  'plugins.cap_tools': {
    en: 'Allow file tools (still requires approval)',
    it: 'Consenti tool file (sempre con approvazione)',
  },
  'plugins.cap_stream': { en: 'Streaming responses', it: 'Risposte in streaming' },
  'plugins.timeout': { en: 'Timeout (s)', it: 'Timeout (s)' },
  'plugins.enabled': { en: 'Active', it: 'Attiva' },
  'plugins.disabled': { en: 'Disabled', it: 'Disattivata' },
  'plugins.save': { en: 'Save plugin', it: 'Salva plugin' },
  'plugins.cancel': { en: 'Cancel', it: 'Annulla' },
  'plugins.edit': { en: 'Edit', it: 'Modifica' },
  'plugins.delete': { en: 'Delete', it: 'Elimina' },
  'plugins.health': { en: 'Check connection', it: 'Verifica connessione' },
  'plugins.health_ok': { en: 'Endpoint reachable', it: 'Endpoint raggiungibile' },
  'plugins.health_fail': { en: 'Unreachable: {error}', it: 'Non raggiungibile: {error}' },
  'plugins.confirm_delete': { en: "Delete plugin '{name}'?", it: "Eliminare il plugin '{name}'?" },
  'plugins.err_required': {
    en: 'Name, endpoint and model are required.',
    it: 'Nome, endpoint e modello sono obbligatori.',
  },
  'plugins.saved': { en: 'Plugin saved.', it: 'Plugin salvato.' },
  'plugins.deleted': { en: 'Plugin deleted.', it: 'Plugin eliminato.' },
  'plugins.error': { en: 'Error while managing plugins.', it: 'Errore nella gestione dei plugin.' },
  'plugins.key_saved': { en: 'Saved key: {masked}', it: 'Chiave salvata: {masked}' },
};

interface I18nContextValue {
  language: Language;
  t: (key: string, vars?: Record<string, string | number>) => string;
}

const I18nContext = createContext<I18nContextValue>({
  language: 'en',
  t: (key, vars) => {
    const entry = translations[key];
    let text = entry ? entry.en : key;
    if (vars) {
      Object.entries(vars).forEach(([name, value]) => {
        text = text.replace(`{${name}}`, String(value));
      });
    }
    return text;
  },
});

export const I18nProvider: React.FC<{ language: Language; children: React.ReactNode }> = ({
  language,
  children,
}) => {
  const value = useMemo<I18nContextValue>(
    () => ({
      language,
      t: (key, vars) => {
        const entry = translations[key];
        let text = entry ? entry[language] || entry.en : key;
        if (vars) {
          Object.entries(vars).forEach(([name, value]) => {
            text = text.replace(`{${name}}`, String(value));
          });
        }
        return text;
      },
    }),
    [language]
  );
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
};

export const useI18n = (): I18nContextValue => useContext(I18nContext);
