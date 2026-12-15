(() => {
  const sections = {
    overview: 'Overview', mail: 'Email & photos', design: 'Design', agreement: 'Agreement',
    payments: 'Payments', production: 'Production & shipping', evidence: 'Evidence',
  };
  const menu = { today: 'Today', clients: 'Clients', mail: 'Inbox', payments: 'Orders & payments',
    design: 'Design studio', evidence: 'Disputes', catalog: 'Catalog' };
  const roleNames = { reference: 'Reference', design: 'Design concept', document: 'Agreement document',
    proof: 'Approval evidence', final: 'Final photo', progress: 'Progress photo', email: 'Email' };
  const engineNames = { manual: 'Manual', chatgpt_web: 'ChatGPT web', gemini_web: 'Gemini web', chrome: 'Gemini (automatic Chrome)',
    gemini: 'Gemini API', openai: 'OpenAI API' };
  const BROWSER = new Set(['chatgpt_web', 'gemini_web']);
  const site = (engine) => (engine === 'gemini_web' ? 'Gemini' : 'ChatGPT');
  const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (item) =>
    ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[item]);
  const button = (label, command, value = '', primary = false, disabled = false) =>
    '<button type="button" class="button' + (primary ? ' primary' : '') + '" data-hub="' + esc(command) +
    '" data-value="' + esc(value) + '"' + (disabled ? ' disabled' : '') + '>' + esc(label) + '</button>';
  const actions = (...controls) => '<div class="hub-actions">' + controls.join('') + '</div>';
  const tag = (label, state = '') => '<span class="hub-tag ' + state + '">' + esc(label) + '</span>';
  const card = (title, content) => '<section class="hub-card"><h2>' + esc(title) + '</h2>' + content + '</section>';
  const row = (title, detail, control = '') => '<div class="hub-row"><div><strong>' + esc(title) +
    '</strong>' + (detail ? '<p class="hint">' + esc(detail) + '</p>' : '') + '</div>' + control + '</div>';
  const board = (left, right) => '<div class="hub-board"><div class="hub-stack">' + left +
    '</div><aside class="hub-stack">' + right + '</aside></div>';
  const hint = (value) => '<p class="hint">' + esc(value) + '</p>';
  const alert = (value, hold = false) => '<p class="hub-alert' + (hold ? ' hold' : '') + '">' + esc(value) + '</p>';
  const field = (label, name, value = '', type = 'text', attributes = '') => '<label class="hub-field"><span>' + esc(label) +
    '</span><input name="' + name + '" type="' + type + '" value="' + esc(value) + '" ' + attributes + '></label>';
  const textarea = (label, name, value = '', attributes = '') => '<label class="hub-field"><span>' + esc(label) +
    '</span><textarea name="' + name + '" ' + attributes + '>' + esc(value) + '</textarea></label>';
  const dropdown = (label, name, options, attributes = '') => '<label class="hub-field"><span>' + esc(label) +
    '</span><select name="' + name + '" aria-label="' + esc(label) + '" ' + attributes + '>' + options + '</select></label>';
  const option = (value, label, selected = false) => '<option value="' + esc(value) + '"' +
    (selected ? ' selected' : '') + '>' + esc(label) + '</option>';
  const checkbox = (name, value, label) => '<label class="hub-field"><span class="hub-check"><input type="checkbox" name="' +
    name + '" value="' + esc(value) + '"><span>' + esc(label) + '</span></span></label>';
  const form = (command, fields, label, value = '') => '<form class="hub-form" data-command="' + command +
    '" data-value="' + esc(value) + '">' + fields + '<div><button type="submit" class="button primary">' +
    esc(label) + '</button></div></form>';
  const details = (name, fields) => '<details><summary>' + esc(name) + '</summary><div class="hub-actions"></div>' + fields + '</details>';
  const flags = (value) => tag(value ? 'Recorded' : 'Pending', value ? 'good' : 'wait');
  const request = (action, options = {}, id = client?.id) => api().studio_action(action, id ?? null, options);
  let clients = [];
  let client = null;
  let state = null;
  let screen = 'today';
  let tab = 'overview';
  let menuFocus = 'today';
  let search = '';
  let working = false;
  let engines = ['manual'];
  let shopifyKey = false;
  let mailbox = null;
  let mailSettings = {};
  let mailReady = false;
  let newSource = null;
  const imageCache = new Map();

  function notice(message) {
    $('hub-feedback').hidden = !message;
    $('hub-feedback').textContent = message || '';
  }

  function setWorking(value) {
    working = value;
    $('hub-content').setAttribute('aria-busy', String(value));
    $('hub-new').disabled = value;
  }

  const money = (cents) => new Intl.NumberFormat('en-US', {
    style: 'currency', currency: client?.currency || 'USD', minimumFractionDigits: 2, maximumFractionDigits: 2,
  }).format(cents / 100);
  const fileById = (id) => client.files.find((file) => file.id === id);
  const fileName = (id) => fileById(id)?.name || '';
  const filesOf = (...kinds) => client.files.filter((file) => kinds.includes(file.kind));
  const fileOptions = (entries, selected) => option('', 'Choose a file…') +
    entries.map((file) => option(file.id, file.name, file.id === selected)).join('');
  const currentDesign = () => client.designs.at(-1);
  const currentAgreement = () => client.agreements.at(-1);
  const currentFinal = () => client.finals.at(-1);
  const recorded = (value) => value ? 'Recorded for ' + value.by + ' · ' + value.date : 'Waiting for the client’s approval';

  function gallery(entries) {
    return '<div class="hub-files">' + entries.map((file) =>
      '<figure class="hub-file"><img alt="" data-hub-preview="' + esc(file.id) + '">' +
      '<figcaption>' + esc(file.label || file.name) + '</figcaption>' + button('Open photo', 'open_file', file.id) + '</figure>').join('') + '</div>';
  }

  function loadImages() {
    for (const image of $('hub-content').querySelectorAll('[data-hub-preview]')) {
      const file = image.dataset.hubPreview;
      const large = image.classList.contains('hub-model-preview');
      const id = client.id;
      const key = [id, file, large].join(':');
      if (!imageCache.has(key)) imageCache.set(key, request('preview', { file, large }, id));
      imageCache.get(key).then(({ preview }) => {
        if (preview) image.src = preview;
        else imageCache.delete(key);
      }).catch(() => imageCache.delete(key));
    }
  }

  function clientForm(entry = {}) {
    return form(client && screen === 'case' ? 'details' : 'create', '<div class="hub-fields">' +
      field('Client name', 'name', entry.name, 'text', 'required maxlength="300"') +
      field('Email', 'email', entry.email, 'email') + field('Event date', 'event', entry.event, 'date') +
      field('Target ship date', 'target_ship', entry.target_ship, 'date') +
      field('Follow-up date', 'followup', entry.followup, 'date') + '</div>' +
      textarea('Client brief', 'brief', entry.brief, 'maxlength="14000"'), screen === 'case' ? 'Save details' : 'Create client file');
  }

  function mailboxFields() {
    return card('Business inbox', hint('Connect a business mailbox once. Save an app password or an OAuth access token as the Business email credential in Settings.') +
      details('Mailbox settings', form('save_mail_settings',
        field('IMAP server', 'host', mailSettings.host, 'text', 'required placeholder="imap.gmail.com"') +
        field('Business email', 'address', mailSettings.address, 'email', 'required') +
        dropdown('Authentication', 'auth', option('app_password', 'App password', mailSettings.auth === 'app_password') +
          option('oauth', 'OAuth access token', mailSettings.auth === 'oauth')), 'Save mailbox settings')) +
      actions(button('Read recent email', 'read_inbox', '', true, !mailReady || !mailSettings.address)) +
      (mailbox ? hint('Inbox for ' + mailbox.address + ' · up to 25 recent messages') : ''));
  }

  function recentMessages() {
    if (!mailbox) return card('Recent messages', hint('Read the inbox when you are ready to add a message to a client file.'));
    if (!mailbox.messages.length) return card('Recent messages', hint('There are no messages in the inbox.'));
    return card('Recent messages', mailbox.messages.map((message) =>
      '<details><summary>' + esc(message.subject) + '</summary>' +
      hint(message.from + (message.date ? ' · ' + message.date : '')) +
      (clients.length ? form('save_inbox_message', dropdown('Client file', 'client_id',
        clients.map((entry) => option(entry.id, entry.name, entry.id === client?.id)).join('')),
      'Save email and photos', message.id) : '') +
      actions(button('Create a client from this email', 'new_from_email', message.id)) + '</details>').join(''));
  }

  function clientList() {
    const query = search.trim().toLowerCase();
    const selected = clients.filter((item) => (item.name + ' ' + item.email).toLowerCase().includes(query));
    $('hub-client-list').innerHTML = '<label class="sr-only" for="hub-search">Find client</label>' +
      '<input class="hub-search" type="search" id="hub-search" placeholder="Find client" value="' + esc(search) +
      '"><div class="hub-client-links">' + selected.map((item) => '<button type="button" data-hub="select" data-value="' +
        esc(item.id) + '" aria-current="' + String(item.id === client?.id && screen === 'case') + '">' +
        esc(item.name) + '<small>' + esc(item.blocked ? 'Payment hold' : item.shipment ? 'Shipped' : item.next) +
        '</small></button>').join('') + '</div>';
  }

  function today() {
    const active = clients.filter((item) => !item.shipment || item.blocked);
    return board(card('Needs your attention', active.length ? active.map((item) =>
      row(item.name, item.next + (item.dispute_deadline ? ' · Respond by ' + item.dispute_deadline :
        item.followup ? ' · Follow up ' + item.followup : ''),
        button('Open client', 'select', item.id))).join('') : hint('Create a client file to start tracking a commission.')),
    card('Upcoming dates', active.filter((item) => item.target_ship || item.event).slice(0, 8).map((item) =>
      row(item.name, item.target_ship ? 'Ship by ' + item.target_ship : 'Event ' + item.event)).join('') ||
      hint('Add a target ship date to show it here.')));
  }

  function paymentSummary() {
    return card('Payments', client.payments.length ?
      '<p class="hub-money">' + esc(money(state.paid_cents)) + '</p>' +
      '<progress aria-label="Installments confirmed" max="' + client.payments.length + '" value="' + state.paid_count +
      '"></progress>' + hint(state.paid_count + ' of ' + client.payments.length + ' installments confirmed · ' +
      money(state.total_cents) + ' total') + actions(button('View payment schedule', 'tab', 'payments')) :
      hint('Add the payment schedule agreed with the client.') + actions(button('Set up payments', 'tab', 'payments')));
  }

  function shippingSummary() {
    if (client.shipment) return card('Shipping', tag('Shipped', 'good') + hint(client.shipment.carrier + ' · ' + client.shipment.tracking));
    const message = state.blocked ? 'Payment hold. Review the order before dispatch.' :
      state.design && state.agreement && state.final && state.fully_paid ? 'Review the carrier and tracking details before dispatch.' :
        'Shipping requires current approvals and all payments confirmed.';
    return card('Shipping', alert(message, state.blocked) + actions(button('Shipping checklist', 'tab', 'production')));
  }

  function overview() {
    const nextTab = state.blocked ? 'evidence' : !state.design ? 'design' : !state.agreement ? 'agreement' :
      !state.initial || (state.final && !state.fully_paid) ? 'payments' : 'production';
    const refs = filesOf('reference').slice(0, 6);
    const steps = [
      ['Inquiry', client.emails.length || client.brief ? 'Brief received' : 'Waiting for details', 'mail', client.emails.length || client.brief],
      ['Design', state.design ? 'Approved' : 'Pending', 'design', state.design],
      ['Agreement', state.agreement ? 'Accepted' : 'Pending', 'agreement', state.agreement],
      ['Production', client.started_at ? 'In progress' : 'On hold', 'production', client.started_at],
      ['Payments', state.paid_count + ' of ' + client.payments.length, 'payments', state.fully_paid],
      ['Shipping', client.shipment ? 'Shipped' : state.blocked ? 'On hold' : 'Pending', 'production', client.shipment],
    ];
    const flow = '<ol class="hub-progress">' + steps.map(([label, detail, target, complete]) =>
      '<li><button type="button" data-hub="tab" data-value="' + target + '" class="' + (complete ? 'done' : '') +
      '"><strong>' + esc(label) + '</strong><small>' + esc(detail) + '</small></button></li>').join('') + '</ol>';
    return board(card('Commission progress',
      flow +
      row('Next action', state.next, button('Open checklist', 'tab', nextTab, true))) +
      card('Client brief', (client.brief ? '<p class="hub-brief">' + esc(client.brief) + '</p>' :
        hint('Save what the client wants in her own words.')) + gallery(refs) +
        details('Edit client details', clientForm(client))),
    paymentSummary() + shippingSummary() + card('Order records', actions(button('Review evidence', 'tab', 'evidence'))));
  }

  function mail() {
    const threads = client.emails.map((email) => card(email.subject,
      hint(email.from + (email.date ? ' · ' + email.date : '')) +
      (email.body ? '<p class="hub-brief">' + esc(email.body) + '</p>' : hint('Open the original email to view its formatting.')) +
      gallery(email.attachments.map(fileById).filter(Boolean)) +
      (email.ignored ? hint(email.ignored + ' attachment(s) remain in the original email.') : '') +
      actions(button('Open original email', 'open_file', email.file)))).join('');
    return board(card('Email & photos', hint('Save the customer’s email as an EML file, then import it here. Supported photos are added to her references.') +
      actions(button('Import saved email', 'import_mail', '', true), button('Add reference photos', 'import_files', 'reference'))) + threads,
    card('Reply draft', form('reply', field('Subject', 'subject', 'Your custom gown', 'text', 'required') +
      textarea('Message', 'body', 'Hi ' + client.name.split(' ')[0] + ',\n\nThank you for sharing your gown ideas.\n', 'required'),
    'Open draft in mail app')));
  }

  function approvalForm(action, version, caption) {
    return form(action, dropdown('Acceptance or approval evidence', 'proof',
      fileOptions(filesOf('email', 'proof', 'document')), 'required') +
      '<div class="hub-fields">' + field('Client name', 'by', client.name, 'text', 'required') +
      field('Date approved', 'date', '', 'date', 'required') + '</div>' +
      textarea('Notes', 'note'), caption, version);
  }

  function design() {
    const latest = currentDesign();
    const rejection = latest?.rejection;
    const job = !rejection || client.generation?.revision_of === latest.version ? client.generation : null;
    const candidate = job?.candidate;
    const optionFields = ['fabric', 'lace', 'color', 'finish'].map((key) =>
      textarea(key[0].toUpperCase() + key.slice(1) + ' options', key + '_options', latest?.options?.[key])).join('');
    const current = latest ? '<img class="hub-model-preview" alt="Current gown design" data-hub-preview="' + esc(latest.image) +
      '">' + hint(recorded(latest.approved)) + Object.entries(latest.materials)
        .filter(([, value]) => value).map(([label, value]) => row(label[0].toUpperCase() + label.slice(1), value)).join('') +
      (Object.values(latest.options || {}).some(Boolean) ? details('Options offered', Object.entries(latest.options)
        .filter(([, value]) => value).map(([label, value]) => row(label[0].toUpperCase() + label.slice(1), value)).join('')) : '') +
      (rejection ? row('Customer requested changes', rejection.reason) :
        !latest.approved ? details('Record design approval', approvalForm('approve_design', latest.version, 'Record approval')) +
          details('Record changes requested by the customer', form('reject_design',
            textarea('Why did the customer reject this design? What should change?', 'reason', '',
              'required maxlength="4000"'), 'Save customer feedback', latest.version)) : '') :
      hint('Generate a concept or upload one to start a design version.');
    const imageChoices = [...filesOf('design'), ...filesOf('reference')];
    return board(card(latest ? 'Design v' + latest.version : 'Design preview', current +
      actions(button('Add a design image', 'import_files', 'design'), button('Add approval evidence', 'import_files', 'proof')) +
      (latest ? actions(button('Use design in client try-on', 'try_on', latest.image)) : '') +
      details('Save a new design version', form('save_design', dropdown('Design image', 'image',
        fileOptions(imageChoices, candidate), 'required') + '<div class="hub-fields">' +
        ['fabric', 'lace', 'color', 'finish'].map((key) => field(key[0].toUpperCase() + key.slice(1), key,
          latest?.materials[key] || '')).join('') + '</div>' + textarea('Design notes', 'notes', latest?.materials.notes) +
        details('Record the options offered', '<div class="hub-fields">' + optionFields + '</div>'),
      'Save design version'))) + card('Earlier versions', client.designs.length > 1 ? client.designs.slice(0, -1).reverse().map((entry) =>
      row('Design v' + entry.version, entry.rejection?.reason || recorded(entry.approved),
        button('Open image', 'open_file', entry.image))).join('') :
      hint('Saved versions will appear here.')),
    card(rejection ? 'Generate a revision' : 'Generate a concept', form('generate',
      (rejection ? hint('DBLA will include design v' + latest.version + ' and the customer’s feedback.') : '') +
      textarea(rejection ? 'Additional instructions (optional)' : 'Design instructions', 'brief', '',
        rejection ? 'maxlength="9000"' : 'required maxlength="9000"') +
      dropdown('Image engine', 'engine', engines.map((name) => option(name, engineNames[name] || name)).join('')) +
      hint(rejection ? 'Select up to seven additional reference photos.' : 'Select up to eight inspiration photos.') +
      filesOf('reference', 'design').filter((file) => !rejection || file.id !== latest.image)
        .map((file) => checkbox('refs', file.id, file.label || file.name)).join('') +
      checkbox('consent', 'yes', 'I have permission to send these images and design instructions to the chosen service.'),
      rejection ? 'Prepare revision' : 'Prepare concept') +
      (job && !candidate ? actions(button('Open job files', 'open_job'), button('Copy prompt', 'copy_prompt'),
        ...(BROWSER.has(job.engine) ? [button(`Open or retry ${site(job.engine)} draft`, 'browser_draft'),
          button('Copy download path', 'copy_download_path')] : []),
        button('Import result', 'import_files', 'design')) : '')) +
      card('Photo references', gallery(filesOf('reference')) + actions(button('Add references', 'import_files', 'reference')) +
      (filesOf('reference').length ? details('Label a reference', form('label_reference',
        dropdown('Reference image', 'file', fileOptions(filesOf('reference')), 'required') +
        field('Feature to use', 'label', '', 'text', 'required placeholder="Floral lace for the bodice"'), 'Save label')) : '')));
  }

  function agreement() {
    const current = currentAgreement();
    const approved = current?.accepted;
    const stale = current && (current.design !== currentDesign()?.version || current.plan !== client.plan_revision);
    const draft = current && !approved && !stale ? details('Prepare an email requesting acceptance',
      hint('Attach ' + fileName(current.document) + ' to the draft in your mail app before you send it.') +
      form('reply', field('Subject', 'subject', 'Please review your custom gown agreement', 'text', 'required') +
        textarea('Message', 'body', 'Hi ' + client.name.split(' ')[0] + ',\n\nPlease review the attached agreement v' +
          current.version + ' for design v' + current.design + '. Let me know if you have questions. Please reply with your acceptance once you have reviewed it.\n', 'required'),
      'Open agreement email draft')) : '';
    return board(card('Commission agreement',
      hint('Use the store’s approved agreement. Upload the exact document and record how the customer accepted it.') +
      (!client.payments.length ? actions(button('Set up the payment schedule', 'tab', 'payments')) : '') +
      (current ? row('Agreement v' + current.version, 'Design v' + current.design + ' · ' + fileName(current.document),
        button('Open document', 'open_file', current.document)) + hint(recorded(approved)) +
        (stale ? alert('The design or payment schedule changed. Add a new agreement for the current terms.') : '') : '') +
      actions(button('Add agreement document', 'import_files', 'document'), button('Add acceptance evidence', 'import_files', 'proof')) +
      details('Save an agreement version', form('save_agreement', dropdown('Agreement PDF or text file', 'document',
        fileOptions(filesOf('document')), 'required'), 'Save agreement version')) +
      draft +
      (current && !approved && !stale ? details('Record customer acceptance',
        approvalForm('accept_agreement', current.version, 'Record acceptance')) : '')) +
      (client.agreements.length > 1 ? card('Earlier agreements', client.agreements.slice(0, -1).reverse().map((entry) =>
        row('Agreement v' + entry.version, 'Design v' + entry.design + ' · ' + recorded(entry.accepted),
          button('Open document', 'open_file', entry.document))).join('')) : ''),
    card('Before production', row('Design approved', 'Current version', flags(state.design)) +
      row('Agreement accepted', 'Current design version', flags(state.agreement)) + row('Initial payment', 'Shopify transaction', flags(state.initial)) +
      actions(button('Open production checklist', 'tab', 'production'))));
  }

  function planFields() {
    const existing = client.payments;
    return form('payment_plan', dropdown('Currency', 'currency', ['USD', 'CAD', 'EUR', 'GBP', 'AUD', 'NZD']
      .map((currency) => option(currency, currency, client.currency === currency)).join('')) +
      field('Number of installments', 'count', existing.length || 1, 'number', 'min="1" max="36" required data-hub-count') +
      '<div class="hub-plan-values">' + planRows(Math.max(1, existing.length), existing) + '</div>', 'Save payment schedule');
  }

  function planRows(count, values = []) {
    return Array.from({ length: count }, (_, index) => {
      const current = values[index];
      return '<div class="hub-fields">' + field('Payment ' + (index + 1) + ' amount', 'amount',
        current?.amount ?? (current ? (current.cents / 100).toFixed(2) : ''), 'number', 'min=".01" step=".01" required') +
        field('Due date', 'due', current?.due, 'date') + '</div>';
    }).join('');
  }

  function payments() {
    const linked = client.shopify;
    const available = (linked?.snapshot?.payments || []).filter((entry) =>
      !client.payments.some((payment) => payment.reference === entry.reference) && entry.currency === client.currency);
    const rows = client.payments.map((entry) => '<tr><td>' + entry.number + '</td><td>' + esc(money(entry.cents)) +
      '</td><td>' + esc(entry.due || '—') + '</td><td>' +
      tag(entry.status || 'Pending', entry.status === 'confirmed' ? 'good' : entry.status === 'reversed' ? 'hold' : 'wait') +
      '</td></tr>').join('');
    const paymentChoices = client.payments.filter((entry) => entry.status !== 'confirmed').map((entry) =>
      option(entry.number, 'Installment ' + entry.number + ' · ' + money(entry.cents))).join('');
    const reverseChoices = client.payments.filter((entry) => entry.status === 'confirmed').map((entry) =>
      option(entry.number, 'Installment ' + entry.number + ' · ' + money(entry.cents))).join('');
    const plan = client.payments.some((entry) => entry.status) || client.shipment ? '' :
      details('Edit the payment schedule', planFields());
    return board(card('Installment schedule',
      (rows ? '<table class="hub-table"><thead><tr><th scope="col">No.</th><th scope="col">Amount</th><th scope="col">Due</th>' +
        '<th scope="col">Status</th></tr></thead><tbody>' + rows + '</tbody></table>' : hint('Enter the payment schedule agreed with the client.')) +
      plan + (paymentChoices ? details('Record a payment from Shopify', form('confirm_payment',
        dropdown('Installment', 'number', paymentChoices) + field('Amount received', 'amount', '', 'number', 'min=".01" step=".01" required') +
        field('Shopify transaction reference', 'reference', '', 'text', 'required'), 'Confirm payment')) : '') +
      (available.length && paymentChoices ? details('Match a synced transaction', form('shopify_confirm',
        dropdown('Installment', 'number', paymentChoices) + dropdown('Shopify transaction', 'reference',
          available.map((entry) => option(entry.reference, entry.currency + ' ' + entry.amount + ' · ' +
            (entry.at || '').slice(0, 10) + ' · ' + entry.reference.split('/').at(-1))).join('')), 'Match payment')) : '') +
      (reverseChoices ? details('Record a refund or reversal', form('reverse_payment',
        dropdown('Installment', 'number', reverseChoices) + field('Refund or reversal reference', 'reason', '', 'text', 'required'),
        'Record reversal')) : '')),
    paymentSummary() + card('Shopify order',
      (linked ? hint((linked.snapshot?.name || 'Order ' + linked.order) +
        (linked.snapshot ? ' · ' + linked.snapshot.financial_status + ' · Checked ' + linked.snapshot.at.slice(0, 10) : '')) : '') +
      (linked ? actions(button('Open in Shopify', 'shopify_open'), button('Read transactions', 'shopify_sync', '', false, !shopifyKey)) : '') +
      (!shopifyKey ? hint('For automatic reading, add an Admin API token in Settings. You can also record confirmed payments manually.') : '') +
      details(linked ? 'Edit order link' : 'Link an order', form('shopify_link',
        field('Store domain', 'shop', linked?.shop, 'text', 'required placeholder="your-store.myshopify.com"') +
        field('Numeric order ID', 'order', linked?.order, 'text', 'required inputmode="numeric"'), 'Link order'))) +
      shippingSummary());
  }

  function production() {
    const final = currentFinal();
    const canStart = state.design && state.agreement && state.initial && !state.blocked;
    const canShip = client.started_at && state.design && state.agreement && state.final &&
      state.fully_paid && !state.blocked && !client.shipment;
    return board(card('Production checklist',
      row('Design approval', 'Current version', flags(state.design)) +
      row('Agreement acceptance', 'Current design version', flags(state.agreement)) +
      row('First payment', 'Confirmed in the payment schedule', flags(state.initial)) +
      (client.started_at ? hint('Production started ' + client.started_at.slice(0, 10)) :
        actions(button('Start production', 'start', '', true, !canStart)))) +
      card('Finished gown', actions(button('Add progress photos', 'import_files', 'progress'),
        button('Add final photos', 'import_files', 'final'), button('Add approval evidence', 'import_files', 'proof')) +
        (final ? hint('Photo set v' + final.version + ' · ' + recorded(final.approved)) +
          gallery(final.photos.map(fileById).filter(Boolean)) : hint('Add the workshop’s actual photos of the finished gown.')) +
        (client.started_at && !client.shipment ? details('Save a final photo set', form('save_finals',
          filesOf('final').map((item) => checkbox('photos', item.id, item.name)).join('') ||
            hint('Add final photos first.'), 'Save photo set')) : '') +
        (final && !final.approved ? details('Record final photo approval',
          approvalForm('approve_finals', final.version, 'Record approval')) : '') +
        (filesOf('progress').length ? details('Progress photos', gallery(filesOf('progress'))) : '')),
    shippingSummary() + card('Dispatch checklist',
      row('Current agreement and design', '', flags(state.design && state.agreement)) +
      row('Final photos approved', '', flags(state.final)) +
      row('All installments confirmed', '', flags(state.fully_paid)) +
      row('Payment hold', '', tag(state.blocked ? 'On hold' : 'Clear', state.blocked ? 'hold' : 'good')) +
      (!canShip ? '' : form('ship', field('Carrier', 'carrier', '', 'text', 'required') +
        field('Tracking number', 'tracking', '', 'text', 'required'), 'Record shipment'))));
  }

  function evidence() {
    const open = client.dispute;
    const files = client.files.map((entry) => checkbox('files', entry.id, roleNames[entry.kind] + ' · ' + entry.name)).join('');
    return board(card('Evidence file', hint('Select only the files needed for review. The ZIP contains private order information and stays in the local workspace.') +
      form('export', files || hint('The order record and timeline can be exported now.'), 'Create private evidence ZIP') +
      actions(button('Open export folder', 'open_exports'))) +
      card('Order timeline', client.timeline.slice().reverse().map((event) =>
        row(event.event, new Date(event.at).toLocaleString())).join('')),
    card('Payment dispute', open ? alert('Dispute ' + open.reference + (open.deadline ? ' · Respond by ' + open.deadline : ''), true) +
      details('Record dispute outcome', form('close_dispute', dropdown('Verified outcome', 'outcome',
        option('won', 'Won') + option('lost', 'Lost') + option('other', 'Other resolution')) +
        textarea('Resolution details', 'note', '', 'required'), 'Close dispute')) :
      hint('Record the reference and response deadline shown in Shopify.') +
      details('Record an open dispute', form('open_dispute', field('Dispute reference', 'reference', '', 'text', 'required') +
        field('Response deadline', 'deadline', '', 'date'), 'Place order on hold'))) +
      (client.shopify?.snapshot?.disputes?.length ? card('Shopify dispute status',
        client.shopify.snapshot.disputes.map((item) => row(item.initiatedAs.replaceAll('_', ' '),
          item.id.split('/').at(-1), tag(item.status.replaceAll('_', ' '),
            client.shopify.snapshot.active_disputes.some((value) => value.id === item.id) ? 'hold' : ''))).join('') +
        actions(button('Open in Shopify', 'shopify_open'))) : '') +
      (client.payment_hold ? card('Payment hold', alert(client.payment_hold, true) +
        details('Clear after reconciling the balance', form('clear_hold',
          textarea('What you verified in Shopify', 'note', '', 'required'), 'Clear hold'))) : '') + shippingSummary());
  }

  function landing() {
    const currentMenu = menuFocus;
    if (currentMenu === 'today') return today();
    if (currentMenu === 'mail') return board(recentMessages(), mailboxFields());
    const titles = { clients: 'Clients', mail: 'Client inbox', payments: 'Orders & payments',
      design: 'Design studio', evidence: 'Payment holds' };
    const selected = currentMenu === 'evidence' ? clients.filter((entry) => entry.blocked) : clients;
    return card(titles[currentMenu], selected.map((entry) =>
      row(entry.name, entry.blocked ? 'Payment hold' : entry.next, button('Open client', 'select', entry.id))).join('') ||
      hint(currentMenu === 'evidence' ? 'No client files have a recorded payment hold.' : 'Create a client file to get started.'));
  }

  function render() {
    const inCase = screen === 'case' && client;
    $('hub-nav').innerHTML = Object.entries(menu).map(([id, label]) =>
      '<button type="button" data-hub="menu" data-value="' + id + '" class="hub-nav-button"' +
      (id === menuFocus ? ' aria-current="page"' : '') + '>' + label + '</button>').join('');
    clientList();
    $('hub-tabs').hidden = !inCase;
    $('hub-tabs').innerHTML = Object.entries(sections).map(([id, label]) =>
      '<button type="button" data-hub="tab" data-value="' + id + '" class="hub-tab"' +
      (id === tab ? ' aria-current="page"' : '') + '>' + label + '</button>').join('');
    $('hub-title').textContent = inCase ? client.name : screen === 'new' ? 'New client' : menu[menuFocus];
    $('hub-breadcrumb').textContent = inCase ? 'Clients / Custom commissions' : 'DBLA Studio / Store hub';
    $('hub-subtitle').textContent = inCase ? [client.event && 'Event ' + client.event,
      client.target_ship && 'Target ship ' + client.target_ship, state.next].filter(Boolean).join(' · ') : '';
    const views = { overview, mail, design, agreement, payments, production, evidence };
    $('hub-content').innerHTML = inCase ? views[tab]() : screen === 'new' ? card('Client details',
      (newSource ? hint('This will also save the selected email and its supported attachments.') : '') +
      clientForm(newSource?.details)) : landing();
    if (inCase) loadImages();
  }

  async function loadClients() {
    const result = await request('list');
    if (result.error) throw new Error(result.error);
    clients = result.clients;
  }

  async function loadMailSettings() {
    const result = await request('mail_settings');
    if (result.error) throw new Error(result.error);
    mailSettings = result.mail;
    mailReady = result.ready;
  }

  function messageOptions(id) {
    return { message_id: id, address: mailbox.address, host: mailbox.host, identity: mailbox.identity };
  }

  async function work(action) {
    if (working) return;
    setWorking(true);
    notice('');
    try {
      await action();
    } catch (error) {
      notice(error.message || String(error));
    } finally {
      setWorking(false);
    }
  }

  async function mutate(command, options = {}) {
    const result = await request(command, options, options.client_id || client?.id);
    if (result.error) throw new Error(result.error);
    if (result.client) {
      client = result.client;
      state = result.status;
      screen = 'case';
      await loadClients();
      render();
    }
    if (command === 'create' && newSource) {
      const message = newSource.id;
      newSource = null;
      tab = 'mail';
      try {
        await mutate('save_inbox_message', messageOptions(message));
      } catch (error) {
        notice('The client file was created. The email could not be saved. ' + error.message);
      }
      return;
    }
    if (command === 'read_inbox') {
      mailbox = result;
      render();
    } else if (command === 'save_mail_settings') {
      mailbox = null;
      mailSettings = result.mail;
      mailReady = result.ready;
      render();
      notice('Mailbox settings saved.');
    }
    if (result.warning) notice(result.warning);
    else if (command === 'try_on') window.openHubTryOn?.(result);
    else if (result.path) notice('Saved locally at ' + result.path);
    else if (result.download) {
      const name = site(client.generation?.engine);
      const status = {
        signin: `Sign in to ${name} in Chrome, then click Open or retry ${name} draft.`,
        verify: `Complete the verification in Chrome, then click Open or retry ${name} draft.`,
        busy: `Another ${name} draft is being prepared. Try again when it finishes.`,
        ready: `Check the photos and prompt in Chrome, then click Send.`,
      }[result.browser?.step] || 'Try opening the draft again, or open the job files to attach the photos and paste the prompt yourself.';
      notice(status + (result.browser?.automatic_download
        ? ' Keep the tab open for automatic download.'
        : ' Save the result to ' + result.download + ' or import it manually.'));
    }
    else if (result.staged) {
      if (BROWSER.has(client.generation?.engine)) {
        notice(`Preparing the ${site(client.generation.engine)} draft in Chrome…`);
        await mutate('browser_draft');
      } else {
        notice('Design job prepared. Use Open job files or Copy prompt.');
      }
    }
    else if (result.copied) notice('Prompt copied.');
    else if (result.copied_path) notice('Download path copied.');
    else if (result.opened === false) notice('Windows could not find an app to open this file or draft.');
  }

  $('hub-view').addEventListener('click', (event) => {
    const control = event.target.closest('button[data-hub]');
    if (!control || working) return;
    const command = control.dataset.hub;
    const value = control.dataset.value;
    if (command === 'menu') {
      if (value === 'catalog') {
        openMode('catalog');
        return;
      }
      menuFocus = value;
      screen = 'today';
      if (value === 'mail') void work(async () => { await loadMailSettings(); render(); });
      else render();
    } else if (command === 'select') {
      void work(async () => {
        const result = await request('load', {}, value);
        if (result.error) throw new Error(result.error);
        client = result.client;
        state = result.status;
        screen = 'case';
        tab = Object.hasOwn(sections, menuFocus) ? menuFocus : 'overview';
        if (menuFocus === 'today') menuFocus = 'clients';
        render();
        $('hub-title').focus();
      });
    } else if (command === 'tab') {
      tab = value;
      render();
    } else if (command === 'new_from_email') {
      const message = mailbox?.messages.find((entry) => entry.id === value);
      if (!message) return;
      const address = message.from.match(/<([^<>]+)>/)?.[1] || message.from;
      const from = message.from.split('<')[0].trim().replace(/^"|"$/g, '');
      newSource = { id: value, details: { email: address, name: from === address ? '' : from } };
      screen = 'new';
      render();
      $('hub-title').focus();
    } else {
      void work(() => mutate(command, { file: value, kind: value }));
    }
  });

  $('hub-new').onclick = () => { newSource = null; screen = 'new'; menuFocus = 'clients'; render(); $('hub-title').focus(); };
  $('hub-view').addEventListener('input', (event) => {
    if (event.target.id !== 'hub-search') return;
    search = event.target.value;
    const caret = event.target.selectionStart;
    clientList();
    $('hub-search').focus();
    if (caret !== null) $('hub-search').setSelectionRange(caret, caret);
  });
  $('hub-content').addEventListener('change', (event) => {
    if (!event.target.matches('[data-hub-count]')) return;
    const count = Number(event.target.value);
    if (!Number.isInteger(count) || count < 1 || count > 36) return;
    const container = event.target.form.querySelector('.hub-plan-values');
    const values = [...container.querySelectorAll('.hub-fields')].map((row) => ({
      amount: row.querySelector('[name=amount]').value, due: row.querySelector('[name=due]').value,
    }));
    container.innerHTML = planRows(count, values);
  });
  $('hub-content').addEventListener('submit', (event) => {
    const target = event.target.closest('form[data-command]');
    if (!target) return;
    event.preventDefault();
    let command = target.dataset.command;
    const fields = new FormData(target);
    const data = Object.fromEntries(fields);
    if (target.dataset.value) data.version = Number(target.dataset.value);
    if (data.number) data.number = Number(data.number);
    if (command === 'payment_plan') data.entries = fields.getAll('amount').map((amount, index) =>
      ({ amount, due: fields.getAll('due')[index] }));
    if (command === 'save_finals') data.photos = fields.getAll('photos');
    if (command === 'export') data.files = fields.getAll('files');
    if (command === 'generate') {
      data.refs = fields.getAll('refs');
      data.consent = fields.has('consent');
    }
    if (command === 'open_dispute' || command === 'close_dispute') {
      data.open = command === 'open_dispute';
      command = 'dispute';
    }
    if (command === 'create') tab = 'overview';
    if (command === 'save_inbox_message') {
      Object.assign(data, messageOptions(target.dataset.value));
      tab = 'mail';
    }
    void work(() => mutate(command, data));
  });

  window.configureStoreHub = (settings) => {
    engines = settings.generators;
    shopifyKey = Boolean(settings.keys?.shopify && settings.keys.shopify !== 'missing');
    mailReady = Boolean(settings.keys?.mail && settings.keys.mail !== 'missing');
    if (!$('hub-view').hidden) render();
  };
  window.openStoreHub = () => work(async () => {
    await loadClients();
    render();
  });
})();
