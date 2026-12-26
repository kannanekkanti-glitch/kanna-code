import 'package:flutter/material.dart';

import '../app/theme.dart';
import '../state/kanna_controller.dart';
import '../widgets/status_badge.dart';

class IDEWorkspaceScreen extends StatefulWidget {
  final KannaController controller;

  const IDEWorkspaceScreen({super.key, required this.controller});

  @override
  State<IDEWorkspaceScreen> createState() => _IDEWorkspaceScreenState();
}

class _IDEWorkspaceScreenState extends State<IDEWorkspaceScreen> {
  final _editorCtrl = TextEditingController();
  final _agentCtrl = TextEditingController();
  final _termCtrl = TextEditingController();

  bool _loading = false;
  bool _showTerminal = true;
  bool _diffMode = false;
  int _rightTab = 0; // 0: Agent, 1: Steps, 2: Artifacts

  String _rootName = 'workspace';
  List<Map<String, dynamic>> _tree = const [];
  String _activePath = '';
  String _savedContent = '';
  String _currentDiff = '';
  String _terminalOutput =
      'KANNA CODE Terminal ready. Destructive commands are blocked without approval.';

  final List<Map<String, dynamic>> _messages = [
    {
      'role': 'agent',
      'text':
          'Welcome to KANNA CODE (Antigravity IDE mode).\nTry: "List files in workspace", "Create hello.py", or "Prepare my daily plan using Gmail, Calendar and GitHub."',
      'tools': <Map<String, dynamic>>[],
    },
  ];
  List<Map<String, dynamic>> _steps = [
    {'title': 'Workspace ready', 'status': 'done'},
    {'title': 'Ask Agent to inspect code or automate tasks', 'status': 'pending'},
  ];
  final List<Map<String, dynamic>> _artifacts = [];

  @override
  void initState() {
    super.initState();
    _loadTree();
  }

  @override
  void dispose() {
    _editorCtrl.dispose();
    _agentCtrl.dispose();
    _termCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadTree() async {
    setState(() => _loading = true);
    try {
      final data = await widget.controller.api.request('GET', '/api/workspace/tree')
          as Map<String, dynamic>;
      final entries = (data['entries'] as List<dynamic>? ?? const [])
          .map((e) => Map<String, dynamic>.from(e as Map))
          .toList();
      setState(() {
        _rootName = data['root_name']?.toString() ?? 'workspace';
        _tree = entries;
      });
      if (_activePath.isEmpty) {
        for (final e in entries) {
          if (e['type'] == 'file') {
            await _openFile(e['path'].toString());
            break;
          }
        }
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text('Workspace error: $e')));
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _openFile(String path) async {
    try {
      final enc = Uri.encodeComponent(path);
      final data = await widget.controller.api
          .request('GET', '/api/workspace/file?path=$enc') as Map<String, dynamic>;
      final content = data['content']?.toString() ?? '';
      setState(() {
        _activePath = data['path']?.toString() ?? path;
        _savedContent = content;
        _editorCtrl.text = content;
        _diffMode = false;
      });
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text('Open failed: $e')));
      }
    }
  }

  Future<void> _saveFile() async {
    if (_activePath.isEmpty) return;
    try {
      final res = await widget.controller.api.request('PUT', '/api/workspace/file', body: {
        'path': _activePath,
        'content': _editorCtrl.text,
      }) as Map<String, dynamic>;
      setState(() {
        _savedContent = _editorCtrl.text;
        _currentDiff = res['diff']?.toString() ?? '';
      });
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Saved $_activePath (+${res['additions']}/-${res['deletions']})')),
        );
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text('Save failed: $e')));
      }
    }
  }

  Future<void> _newFileDialog() async {
    final ctrl = TextEditingController();
    final created = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('New Workspace File'),
        content: TextField(
          controller: ctrl,
          autofocus: true,
          decoration: const InputDecoration(hintText: 'e.g. src/helper.py'),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
          FilledButton(
            onPressed: () => Navigator.pop(ctx, ctrl.text.trim()),
            child: const Text('Create'),
          ),
        ],
      ),
    );
    ctrl.dispose();
    if (created == null || created.isEmpty) return;
    await widget.controller.api.request('PUT', '/api/workspace/file', body: {
      'path': created,
      'content': '',
    });
    await _loadTree();
    await _openFile(created);
  }

  Future<void> _toggleDiffMode(bool diff) async {
    if (diff && _activePath.isNotEmpty) {
      final res = await widget.controller.api.request('POST', '/api/workspace/diff', body: {
        'path': _activePath,
        'new_content': _editorCtrl.text,
      }) as Map<String, dynamic>;
      _currentDiff = res['diff']?.toString() ?? '';
    }
    setState(() => _diffMode = diff);
  }

  Future<void> _runTerminal() async {
    final cmd = _termCtrl.text.trim();
    if (cmd.isEmpty) return;
    _termCtrl.clear();
    setState(() => _terminalOutput += '\n\$ $cmd\n');
    try {
      final res = await widget.controller.api.request('POST', '/api/workspace/terminal', body: {
        'command': cmd,
      }) as Map<String, dynamic>;
      final stdout = res['stdout']?.toString() ?? '';
      final stderr = res['stderr']?.toString() ?? '';
      final exitCode = res['exit_code'];
      setState(() {
        _terminalOutput += stdout + stderr;
        if (exitCode != null) _terminalOutput += '\n[exit $exitCode]\n';
      });
    } catch (e) {
      setState(() => _terminalOutput += '[BLOCKED] $e\n');
    }
  }

  Future<void> _sendAgent([String? preset]) async {
    final prompt = (preset ?? _agentCtrl.text).trim();
    if (prompt.isEmpty) return;
    if (preset == null) _agentCtrl.clear();
    setState(() {
      _messages.add({'role': 'user', 'text': prompt, 'tools': <Map<String, dynamic>>[]});
      _rightTab = 0;
    });
    try {
      final res = await widget.controller.api.request('POST', '/api/workspace/agent', body: {
        'prompt': prompt,
      }) as Map<String, dynamic>;
      if (res['mode'] == 'workspace') {
        final rawDiff = res['proposed_diff'];
        final rawArtifact = res['artifact'];
        setState(() {
          _steps = (res['steps'] as List<dynamic>? ?? const [])
              .map((e) => Map<String, dynamic>.from(e as Map))
              .toList();
          if (rawDiff is Map) {
            _currentDiff = rawDiff['diff']?.toString() ?? '';
            _diffMode = true;
          }
          if (rawArtifact is Map) {
            _artifacts.insert(0, Map<String, dynamic>.from(rawArtifact));
          }
          _messages.add({
            'role': 'agent',
            'text': res['reply']?.toString() ?? '',
            'tools': (res['tool_calls'] as List<dynamic>? ?? const [])
                .map((e) => Map<String, dynamic>.from(e as Map))
                .toList(),
            'proposed_diff': rawDiff is Map ? Map<String, dynamic>.from(rawDiff) : null,
            'applied': false,
          });
        });
      } else {
        await widget.controller.executeCommand(prompt);
        final run = widget.controller.activeRun;
        if (run != null) {
          setState(() {
            _steps = run.steps
                .map((s) => {
                      'title': s.title,
                      'status': s.status == 'succeeded' ? 'done' : s.status,
                    })
                .toList();
            if (run.summary != null && run.summary!.isNotEmpty) {
              _artifacts.insert(0, {
                'title': run.intent,
                'type': 'markdown',
                'content': run.summary!,
              });
            }
            _messages.add({
              'role': 'agent',
              'text': run.summary ?? 'Status: ${run.status}',
              'tools': run.steps
                  .map((s) => {'tool': s.toolName, 'status': s.status})
                  .toList(),
            });
          });
        }
      }
    } catch (e) {
      setState(() => _messages.add({
            'role': 'agent',
            'text': 'Error: $e',
            'tools': <Map<String, dynamic>>[],
          }));
    }
  }

  Future<void> _applyDiff(int msgIndex) async {
    final diff = _messages[msgIndex]['proposed_diff'] as Map<String, dynamic>?;
    if (diff == null) return;
    final path = diff['path'].toString();
    final content = diff['new_content']?.toString() ?? '';
    await widget.controller.api.request('PUT', '/api/workspace/file', body: {
      'path': path,
      'content': content,
    });
    setState(() {
      _messages[msgIndex]['applied'] = true;
      _steps = _steps.map((s) => {...s, 'status': 'done'}).toList();
    });
    await _loadTree();
    await _openFile(path);
  }

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final isWide = MediaQuery.of(context).size.width >= 980;
    final dirty = _activePath.isNotEmpty && _editorCtrl.text != _savedContent;

    final explorerPane = Container(
      width: isWide ? 220 : double.infinity,
      decoration: BoxDecoration(
        color: cs.surface,
        border: Border(right: BorderSide(color: Theme.of(context).dividerColor)),
      ),
      child: Column(
        children: [
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
            child: Row(
              children: [
                Expanded(
                  child: Text(
                    _rootName.toUpperCase(),
                    style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700),
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
                IconButton(
                  tooltip: 'New File',
                  icon: const Icon(Icons.note_add_outlined, size: 18),
                  onPressed: _newFileDialog,
                ),
                IconButton(
                  tooltip: 'Refresh',
                  icon: const Icon(Icons.refresh, size: 18),
                  onPressed: _loadTree,
                ),
              ],
            ),
          ),
          const Divider(height: 1),
          Expanded(
            child: _loading
                ? const Center(child: CircularProgressIndicator())
                : ListView.builder(
                    itemCount: _tree.length,
                    itemBuilder: (ctx, i) {
                      final entry = _tree[i];
                      final path = entry['path'].toString();
                      final isDir = entry['type'] == 'dir';
                      final depth = path.split('/').length - 1;
                      final active = path == _activePath;
                      return ListTile(
                        dense: true,
                        selected: active,
                        contentPadding: EdgeInsets.only(left: 10.0 + depth * 12, right: 8),
                        leading: Icon(
                          isDir ? Icons.folder_outlined : Icons.description_outlined,
                          size: 16,
                        ),
                        title: Text(
                          entry['name'].toString(),
                          style: const TextStyle(fontSize: 12.5),
                          overflow: TextOverflow.ellipsis,
                        ),
                        onTap: isDir ? null : () => _openFile(path),
                      );
                    },
                  ),
          ),
        ],
      ),
    );

    final editorPane = Expanded(
      child: Column(
        children: [
          Container(
            height: 40,
            padding: const EdgeInsets.symmetric(horizontal: 10),
            decoration: BoxDecoration(
              color: cs.surface,
              border: Border(bottom: BorderSide(color: Theme.of(context).dividerColor)),
            ),
            child: Row(
              children: [
                Expanded(
                  child: Text(
                    _activePath.isEmpty
                        ? 'No file open'
                        : '$_activePath${dirty ? ' •' : ''}',
                    style: const TextStyle(fontFamily: 'monospace', fontSize: 12.5, fontWeight: FontWeight.w600),
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
                ChoiceChip(
                  label: const Text('Code'),
                  selected: !_diffMode,
                  onSelected: (_) => _toggleDiffMode(false),
                ),
                const SizedBox(width: 6),
                ChoiceChip(
                  label: const Text('Diff'),
                  selected: _diffMode,
                  onSelected: (_) => _toggleDiffMode(true),
                ),
                const SizedBox(width: 8),
                FilledButton.tonalIcon(
                  onPressed: _activePath.isEmpty ? null : _saveFile,
                  icon: const Icon(Icons.save_outlined, size: 15),
                  label: const Text('Save'),
                ),
                const SizedBox(width: 6),
                IconButton(
                  tooltip: 'Toggle Terminal',
                  icon: Icon(_showTerminal ? Icons.terminal : Icons.terminal_outlined, size: 18),
                  onPressed: () => setState(() => _showTerminal = !_showTerminal),
                ),
              ],
            ),
          ),
          Expanded(
            child: _diffMode
                ? _DiffViewer(diff: _currentDiff)
                : TextField(
                    controller: _editorCtrl,
                    expands: true,
                    maxLines: null,
                    minLines: null,
                    textAlignVertical: TextAlignVertical.top,
                    style: const TextStyle(fontFamily: 'monospace', fontSize: 13, height: 1.5),
                    decoration: const InputDecoration(
                      border: InputBorder.none,
                      enabledBorder: InputBorder.none,
                      focusedBorder: InputBorder.none,
                      contentPadding: EdgeInsets.all(14),
                      hintText: 'Select a file from Explorer or ask the Agent to create one...',
                    ),
                    onChanged: (_) => setState(() {}),
                  ),
          ),
          if (_showTerminal)
            Container(
              height: 155,
              decoration: BoxDecoration(
                color: cs.surface,
                border: Border(top: BorderSide(color: Theme.of(context).dividerColor)),
              ),
              child: Column(
                children: [
                  Expanded(
                    child: SingleChildScrollView(
                      padding: const EdgeInsets.all(10),
                      child: Align(
                        alignment: Alignment.topLeft,
                        child: SelectableText(
                          _terminalOutput,
                          style: const TextStyle(fontFamily: 'monospace', fontSize: 12),
                        ),
                      ),
                    ),
                  ),
                  const Divider(height: 1),
                  Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                    child: Row(
                      children: [
                        const Text('\$ ', style: TextStyle(fontFamily: 'monospace', color: KannaTheme.secondaryAccent, fontWeight: FontWeight.bold)),
                        Expanded(
                          child: TextField(
                            controller: _termCtrl,
                            style: const TextStyle(fontFamily: 'monospace', fontSize: 12),
                            decoration: const InputDecoration(
                              isDense: true,
                              border: InputBorder.none,
                              enabledBorder: InputBorder.none,
                              focusedBorder: InputBorder.none,
                              hintText: 'Run workspace command...',
                            ),
                            onSubmitted: (_) => _runTerminal(),
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
        ],
      ),
    );

    final agentPane = Container(
      width: isWide ? 340 : double.infinity,
      decoration: BoxDecoration(
        color: cs.surface,
        border: Border(left: BorderSide(color: Theme.of(context).dividerColor)),
      ),
      child: Column(
        children: [
          Row(
            children: [
              _RightTabBtn(label: 'Agent', active: _rightTab == 0, onTap: () => setState(() => _rightTab = 0)),
              _RightTabBtn(label: 'Steps', active: _rightTab == 1, onTap: () => setState(() => _rightTab = 1)),
              _RightTabBtn(label: 'Artifacts', active: _rightTab == 2, onTap: () => setState(() => _rightTab = 2)),
            ],
          ),
          const Divider(height: 1),
          Expanded(
            child: _rightTab == 0
                ? ListView.builder(
                    padding: const EdgeInsets.all(10),
                    itemCount: _messages.length,
                    itemBuilder: (ctx, idx) {
                      final m = _messages[idx];
                      final isUser = m['role'] == 'user';
                      final tools = (m['tools'] as List<dynamic>? ?? const []);
                      final diff = m['proposed_diff'] as Map<String, dynamic>?;
                      return Card(
                        margin: const EdgeInsets.only(bottom: 10),
                        color: isUser ? cs.primaryContainer.withOpacity(0.45) : null,
                        child: Padding(
                          padding: const EdgeInsets.all(10),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                isUser ? 'YOU' : '✦ KANNA AGENT',
                                style: const TextStyle(fontSize: 10, fontWeight: FontWeight.w700),
                              ),
                              const SizedBox(height: 4),
                              SelectableText(m['text']?.toString() ?? '', style: const TextStyle(fontSize: 12.5)),
                              ...tools.map((t) {
                                final tm = Map<String, dynamic>.from(t as Map);
                                return Padding(
                                  padding: const EdgeInsets.only(top: 6),
                                  child: Row(
                                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                    children: [
                                      Expanded(child: Text(tm['tool']?.toString() ?? '', style: const TextStyle(fontFamily: 'monospace', fontSize: 11))),
                                      StatusBadge(label: tm['status']?.toString() ?? ''),
                                    ],
                                  ),
                                );
                              }),
                              if (diff != null) ...[
                                const SizedBox(height: 8),
                                Row(
                                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                  children: [
                                    Expanded(
                                      child: Text(
                                        '${diff['path']} (+${diff['additions']}/-${diff['deletions']})',
                                        style: const TextStyle(fontFamily: 'monospace', fontSize: 11),
                                      ),
                                    ),
                                    if (m['applied'] == true)
                                      const StatusBadge(label: 'applied')
                                    else
                                      FilledButton(
                                        onPressed: () => _applyDiff(idx),
                                        style: FilledButton.styleFrom(padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4)),
                                        child: const Text('Apply', style: TextStyle(fontSize: 11)),
                                      ),
                                  ],
                                ),
                              ],
                            ],
                          ),
                        ),
                      );
                    },
                  )
                : _rightTab == 1
                    ? ListView(
                        padding: const EdgeInsets.all(10),
                        children: _steps
                            .map((s) => Card(
                                  margin: const EdgeInsets.only(bottom: 6),
                                  child: ListTile(
                                    dense: true,
                                    leading: StatusBadge(label: s['status']?.toString() ?? 'pending'),
                                    title: Text(s['title']?.toString() ?? '', style: const TextStyle(fontSize: 12.5)),
                                  ),
                                ))
                            .toList(),
                      )
                    : ListView(
                        padding: const EdgeInsets.all(10),
                        children: _artifacts.isEmpty
                            ? const [
                                Padding(
                                  padding: EdgeInsets.all(16),
                                  child: Text('Generated files, diffs, and plans appear here.'),
                                ),
                              ]
                            : _artifacts
                                .map((a) => Card(
                                      margin: const EdgeInsets.only(bottom: 10),
                                      child: Padding(
                                        padding: const EdgeInsets.all(10),
                                        child: Column(
                                          crossAxisAlignment: CrossAxisAlignment.start,
                                          children: [
                                            Text(a['title']?.toString() ?? '', style: const TextStyle(fontFamily: 'monospace', fontWeight: FontWeight.w700)),
                                            const SizedBox(height: 6),
                                            SelectableText(a['content']?.toString() ?? '', style: const TextStyle(fontFamily: 'monospace', fontSize: 11.5)),
                                          ],
                                        ),
                                      ),
                                    ))
                                .toList(),
                      ),
          ),
          const Divider(height: 1),
          Padding(
            padding: const EdgeInsets.all(8),
            child: Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: _agentCtrl,
                    decoration: const InputDecoration(
                      isDense: true,
                      hintText: 'Ask Agent to code, diff, or automate...',
                    ),
                    onSubmitted: (_) => _sendAgent(),
                  ),
                ),
                const SizedBox(width: 6),
                FilledButton(
                  onPressed: _sendAgent,
                  child: const Text('Run'),
                ),
              ],
            ),
          ),
        ],
      ),
    );

    if (isWide) {
      return Row(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [explorerPane, editorPane, agentPane],
      );
    }

    return DefaultTabController(
      length: 3,
      child: Column(
        children: [
          const TabBar(
            tabs: [
              Tab(text: 'Explorer'),
              Tab(text: 'Editor'),
              Tab(text: 'Agent'),
            ],
          ),
          Expanded(
            child: TabBarView(
              children: [
                explorerPane,
                Column(children: [editorPane]),
                agentPane,
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _RightTabBtn extends StatelessWidget {
  final String label;
  final bool active;
  final VoidCallback onTap;

  const _RightTabBtn({required this.label, required this.active, required this.onTap});

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: InkWell(
        onTap: onTap,
        child: Container(
          height: 36,
          alignment: Alignment.center,
          decoration: BoxDecoration(
            border: Border(
              bottom: BorderSide(
                color: active ? Theme.of(context).colorScheme.primary : Colors.transparent,
                width: 2,
              ),
            ),
          ),
          child: Text(
            label,
            style: TextStyle(
              fontSize: 12,
              fontWeight: active ? FontWeight.w700 : FontWeight.w500,
              color: active ? Theme.of(context).colorScheme.primary : Theme.of(context).colorScheme.onSurfaceVariant,
            ),
          ),
        ),
      ),
    );
  }
}

class _DiffViewer extends StatelessWidget {
  final String diff;

  const _DiffViewer({required this.diff});

  @override
  Widget build(BuildContext context) {
    if (diff.trim().isEmpty) {
      return const Center(
        child: Text('No diff changes yet. Edit a file or ask the Agent to draft one.'),
      );
    }
    final lines = diff.split('\n');
    return ListView.builder(
      padding: const EdgeInsets.all(10),
      itemCount: lines.length,
      itemBuilder: (ctx, i) {
        final ln = lines[i];
        Color? bg;
        Color? fg;
        if (ln.startsWith('+++') || ln.startsWith('---') || ln.startsWith('@@')) {
          fg = KannaTheme.secondaryAccent;
        } else if (ln.startsWith('+')) {
          bg = KannaTheme.success.withOpacity(0.14);
          fg = KannaTheme.success;
        } else if (ln.startsWith('-')) {
          bg = KannaTheme.danger.withOpacity(0.14);
          fg = KannaTheme.danger;
        }
        return Container(
          color: bg,
          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 1),
          child: SelectableText(
            ln,
            style: TextStyle(fontFamily: 'monospace', fontSize: 12, color: fg),
          ),
        );
      },
    );
  }
}
