const { createApp, ref, onMounted, watch } = Vue;

const app = createApp({
    setup() {
        const DEFAULT_ASSISTANT_MESSAGE = '你好！我是软件版权智能体，可以帮助您处理软件版权相关的需求。请描述您的软件功能和需求，我将为您生成完整的软著申请材料。';
        const STORAGE_NAMESPACE = 'softwareCopyright';
        const STORAGE_VERSION = 1;
        const CURRENT_SESSION_KEY = `${STORAGE_NAMESPACE}.currentSessionId`;
        const LAST_SNAPSHOT_KEY = `${STORAGE_NAMESPACE}.lastSnapshot`;

        const createWelcomeMessage = () => ({
            id: 1,
            role: 'assistant',
            content: DEFAULT_ASSISTANT_MESSAGE,
            displayContent: DEFAULT_ASSISTANT_MESSAGE,
            isStreaming: false
        });

        const createInitialMessages = () => [createWelcomeMessage()];
        const createSessionId = () => `session_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 8)}`;
        const getSessionSnapshotKey = (value) => `${STORAGE_NAMESPACE}.snapshot.${value}`;

        const readStorageValue = (key) => {
            try {
                return window.localStorage.getItem(key);
            } catch (error) {
                console.warn('读取本地存储失败:', error);
                return null;
            }
        };

        const writeStorageValue = (key, value) => {
            try {
                if (value === null || value === undefined) {
                    window.localStorage.removeItem(key);
                } else {
                    window.localStorage.setItem(key, value);
                }
            } catch (error) {
                console.warn('写入本地存储失败:', error);
            }
        };

        const sessionId = ref(readStorageValue(CURRENT_SESSION_KEY) || createSessionId());
        writeStorageValue(CURRENT_SESSION_KEY, sessionId.value);

        const messages = ref(createInitialMessages());
        const inputText = ref('');
        const selectedModel = ref('gpt-5.4');
        const isLoading = ref(false);
        const currentStep = ref(1);

        // 工具名称映射
        const toolNameMap = {
            'handoff_to_requirement_confirm': '需求确认分析',
            'handoff_to_prd_generate': 'PRD文档生成',
            'handoff_to_manual_generate': '使用说明书生成',
            'handoff_to_code_docs': '代码文档生成',
            'handoff_to_archive': '材料归档整理'
        };

        // 当前正在调用的工具
        const currentToolName = ref('');

        // 历史记录相关
        const historyRecords = ref([]);
        const resumeStatus = ref({
            hasCheckpoint: false,
            canContinue: false,
            waitingForInput: false,
            nextNodes: [],
            currentNode: '',
            currentLabel: ''
        });
        const isResumingTask = ref(false);

        // 需求确认相关
        const showRequirementConfirm = ref(false);
        const editRequirement = ref('');
        const originalRequirement = ref('');
        const requirementViewMode = ref('preview'); // 'edit' 或 'preview'


        // 只读模式需求确认窗口
        const showReadonlyRequirement = ref(false);
        const readonlyRequirementContent = ref('');
        const requirementConfirmed = ref(false);
        const requirementGenerationComplete = ref(false);

        // Coordinate Message 显示
        const showCoordinateMessage = ref(false);
        const coordinateMessageContent = ref('');
        const editablePreviewRef = ref(null); // Ref for markdown preview

        // PRD 反馈相关
        const showPrdFeedback = ref(false);
        const showPrdEdit = ref(false);
        const prdContent = ref('');
        const prdFeedback = ref('');

        // PRD 版本对比相关
        const showPrdCompare = ref(false);
        const originalPrd = ref('');
        const rewritePrd = ref('');
        const isPrdSubmitting = ref(false);
        const prdRegenerating = ref(false); // 正在重新生成PRD
        const prdRegenerateComplete = ref(false); // PRD重新生成完成
        const prdGenerateComplete = ref(false); // PRD生成完成
        const waitingForNewPrd = ref(false); // 标志位：是否在等待新的 PRD 内容
        const prdMessageId = ref(null); // 跟踪PRD消息的ID

        // Manual 反馈相关
        const showManualFeedback = ref(false);
        const showManualEdit = ref(false);
        const manualEditMode = ref(''); // 'feedback' 或 'direct'
        const manualContent = ref('');
        const manualFeedback = ref('');
        const isManualSubmitting = ref(false);
        const showManualConfirm = ref(false); // 新增：用户手册确认窗口
        const manualViewMode = ref('preview'); // 新增：'preview' 或 'edit'
        const manualTab = ref('text'); // 新增：'text' 或 'image'
        const manualActiveTab = ref('content'); // 新增：'content' 或 'images'

        // HTML 预览相关
        const staticHtml = ref('');
        const showHtmlPreview = ref(false);
        const htmlRegenerating = ref(false);
        const htmlFileId = ref('');
        const htmlGeneratingProgress = ref(0);
        const htmlGenerating = ref(false);
        const htmlGenerateComplete = ref(false);
        const codeGenProgress = ref(0);
        const codeGenPhaseLabel = ref("");
        const codeGenFileStatus = ref({ frontend: {}, backend: {} }); // 新增：追踪每个文件的状态
        const codeManualResult = ref(null); // 新增：存储提取后的代码与摘要
        const archiveResult = ref(null); // 存储最终归档结果
        const applicationFormData = ref(null); // Step 5 Data
        const applicationFormMd = ref(''); // Step 5 Streaming Markdown
        const codeExtractionFrontendProgress = ref(0);
        const codeExtractionBackendProgress = ref(0);
        const codeExtractionMergeProgress = ref(0);

        // 使用说明书图片上传相关
        const showImageUpload = ref(false);
        const manualImages = ref({}); // 存储图片描述和上传后的路径
        const imageMaskCount = ref(0);
        const manualRegenerating = ref(false);
        const waitingForNewManual = ref(false); // 标志位：是否在等待新的 manual 内容
        const currentPrdConfirmedMessage = ref(null); // 当前的prd_confirmed消息
        const showPrdDetail = ref(false);
        const currentPrdDetailMessage = ref(null);
        const showManualDetail = ref(false); // 专门控制用户手册窗口的显示
        const showManualVersionSelect = ref(false);
        const selectedManualVersion = ref('new');
        const originalManualContent = ref(''); // 保存原始版本内容
        const newManualContent = ref(''); // 保存新版本内容
        const imgDescriptions = ref([]); // 存储图片描述
        const newImgDescriptions = ref([]); // 新版本专属的暂存变量，避免流式生成时展示旧描述
        const originalImgDescriptions = ref([]); // 存储原始图片描述备份

        // Plan-and-Solve HTML 生成进度追踪
        const htmlPlanData = ref(null);       // Planner 返回的完整计划 JSON
        const htmlStepsCompleted = ref(0);    // 已完成的 step 数
        const htmlStepsCurrent = ref(-1);     // 当前正在生成的 step 索引
        const htmlPhaseLabelLive = ref('');   // 当前阶段标签（来自 phase_label 字段）
        const showPlanDetail = ref(false);    // 是否展开规划详情面板
        const showStepsDetail = ref(true);    // 是否展开模块生成面板
        const currentCodeGeneratingMessage = ref(null); // 代码生成进度消息对象
        const currentApplicationFormMessage = ref(null); // 申请表生成进度消息对象
        const showCodePlanDetail = ref(false); // 控制代码规划侧边栏显示
        const codePlanData = ref(null); // 存储代码规划数据（树结构 + 列表）
        const codeGenPlanData = ref(null); // 代码生成/提取阶段的规划进度数据
        const selectedCodePlanTab = ref(0); // 代码规划侧边栏当前选中的 Tab (0: 目录树, 1: 模块详情)

        // 后端交互状态
        const isSubmitting = ref(false);

        // 文件上传相关
        const showFileUpload = ref(false);
        const dragOver = ref(false);
        const uploadedFiles = ref([]);
        const fileInput = ref(null);

        const messageId = ref(2);
        const userScrolledMap = {}; // 存储每个容器的滚动状态
        const lastScrollTopMap = {}; // 存储每个容器的上次滚动位置
        const isRestoringSession = ref(false);
        let persistenceTimer = null;
        let persistenceQueued = false;
        let lastSavedSnapshot = '';

        const persistedStateRefs = {
            messages,
            inputText,
            selectedModel,
            currentStep,
            currentToolName,
            showRequirementConfirm,
            editRequirement,
            originalRequirement,
            requirementViewMode,
            showReadonlyRequirement,
            readonlyRequirementContent,
            requirementConfirmed,
            requirementGenerationComplete,
            showCoordinateMessage,
            coordinateMessageContent,
            showPrdFeedback,
            showPrdEdit,
            prdContent,
            prdFeedback,
            showPrdCompare,
            originalPrd,
            rewritePrd,
            prdRegenerateComplete,
            prdGenerateComplete,
            waitingForNewPrd,
            prdMessageId,
            showManualFeedback,
            showManualEdit,
            manualEditMode,
            manualContent,
            manualFeedback,
            showManualConfirm,
            manualViewMode,
            manualTab,
            manualActiveTab,
            staticHtml,
            showHtmlPreview,
            htmlFileId,
            htmlGeneratingProgress,
            htmlGenerateComplete,
            codeGenProgress,
            codeGenPhaseLabel,
            codeGenFileStatus,
            codeManualResult,
            archiveResult,
            applicationFormData,
            applicationFormMd,
            codeExtractionFrontendProgress,
            codeExtractionBackendProgress,
            codeExtractionMergeProgress,
            showImageUpload,
            imageMaskCount,
            waitingForNewManual,
            showPrdDetail,
            showManualDetail,
            showManualVersionSelect,
            selectedManualVersion,
            originalManualContent,
            newManualContent,
            imgDescriptions,
            newImgDescriptions,
            originalImgDescriptions,
            htmlPlanData,
            htmlStepsCompleted,
            htmlStepsCurrent,
            htmlPhaseLabelLive,
            showPlanDetail,
            showStepsDetail,
            showCodePlanDetail,
            codePlanData,
            codeGenPlanData,
            selectedCodePlanTab,
            showFileUpload
        };

        const cloneSerializable = (value) => {
            if (value === undefined) {
                return undefined;
            }
            return JSON.parse(JSON.stringify(value));
        };

        const getNextMessageId = (messagesList) => {
            const maxId = (messagesList || []).reduce((max, msg) => {
                const currentId = Number(msg && msg.id);
                return Number.isFinite(currentId) ? Math.max(max, currentId) : max;
            }, 1);
            return maxId + 1;
        };

        const formatHistoryTime = (value) => {
            if (!value) {
                return '';
            }

            const date = new Date(value);
            if (Number.isNaN(date.getTime())) {
                return value;
            }

            return new Intl.DateTimeFormat('zh-CN', {
                month: '2-digit',
                day: '2-digit',
                hour: '2-digit',
                minute: '2-digit'
            }).format(date);
        };

        const buildSessionTitle = (messagesList = messages.value) => {
            const firstUserMessage = (messagesList || []).find((msg) => msg && msg.role === 'user' && msg.content);
            if (!firstUserMessage) {
                return '未命名会话';
            }

            return String(firstUserMessage.content).replace(/\s+/g, ' ').trim().slice(0, 40) || '未命名会话';
        };

        const getSessionMaterialUrl = (filename) => `/save/${sessionId.value}/materials/${filename}`;

        const updateResumeStatus = (status) => {
            resumeStatus.value = {
                hasCheckpoint: Boolean(status?.has_checkpoint),
                canContinue: Boolean(status?.can_continue),
                waitingForInput: Boolean(status?.waiting_for_input),
                nextNodes: Array.isArray(status?.next_nodes) ? status.next_nodes : [],
                currentNode: status?.current_node || '',
                currentLabel: status?.current_label || ''
            };
        };

        const buildApiUrl = (path, query = {}) => {
            const url = new URL(path, window.location.origin);
            const effectiveSessionId = query.session_id !== undefined ? query.session_id : sessionId.value;

            if (effectiveSessionId) {
                url.searchParams.set('session_id', effectiveSessionId);
            }

            Object.entries(query).forEach(([key, value]) => {
                if (key === 'session_id') {
                    return;
                }
                if (value !== undefined && value !== null && value !== '') {
                    url.searchParams.set(key, value);
                }
            });

            return `${url.pathname}${url.search}`;
        };

        const fetchWithSession = (path, options = {}, query = {}) => fetch(buildApiUrl(path, query), options);

        const buildDefaultSnapshot = (currentSessionId = sessionId.value) => ({
            version: STORAGE_VERSION,
            sessionId: currentSessionId,
            messages: createInitialMessages(),
            inputText: '',
            selectedModel: 'gpt-5.4',
            currentStep: 1,
            currentToolName: '',
            showRequirementConfirm: false,
            editRequirement: '',
            originalRequirement: '',
            requirementViewMode: 'preview',
            showReadonlyRequirement: false,
            readonlyRequirementContent: '',
            requirementConfirmed: false,
            requirementGenerationComplete: false,
            showCoordinateMessage: false,
            coordinateMessageContent: '',
            showPrdFeedback: false,
            showPrdEdit: false,
            prdContent: '',
            prdFeedback: '',
            showPrdCompare: false,
            originalPrd: '',
            rewritePrd: '',
            prdRegenerateComplete: false,
            prdGenerateComplete: false,
            waitingForNewPrd: false,
            prdMessageId: null,
            showManualFeedback: false,
            showManualEdit: false,
            manualEditMode: '',
            manualContent: '',
            manualFeedback: '',
            showManualConfirm: false,
            manualViewMode: 'preview',
            manualTab: 'text',
            manualActiveTab: 'content',
            staticHtml: '',
            showHtmlPreview: false,
            htmlFileId: '',
            htmlGeneratingProgress: 0,
            htmlGenerateComplete: false,
            codeGenProgress: 0,
            codeGenPhaseLabel: '',
            codeGenFileStatus: { frontend: {}, backend: {} },
            codeManualResult: null,
            archiveResult: null,
            applicationFormData: null,
            applicationFormMd: '',
            codeExtractionFrontendProgress: 0,
            codeExtractionBackendProgress: 0,
            codeExtractionMergeProgress: 0,
            showImageUpload: false,
            manualImages: {},
            imageMaskCount: 0,
            waitingForNewManual: false,
            showPrdDetail: false,
            showManualDetail: false,
            showManualVersionSelect: false,
            selectedManualVersion: 'new',
            originalManualContent: '',
            newManualContent: '',
            imgDescriptions: [],
            newImgDescriptions: [],
            originalImgDescriptions: [],
            htmlPlanData: null,
            htmlStepsCompleted: 0,
            htmlStepsCurrent: -1,
            htmlPhaseLabelLive: '',
            showPlanDetail: false,
            showStepsDetail: true,
            showCodePlanDetail: false,
            codePlanData: null,
            codeGenPlanData: null,
            selectedCodePlanTab: 0,
            showFileUpload: false,
            currentPrdConfirmedMessageId: null,
            currentPrdDetailMessageId: null,
            currentCodeGeneratingMessageId: null,
            currentApplicationFormMessageId: null
        });

        const serializeManualImages = () => {
            const serialized = {};
            Object.entries(manualImages.value || {}).forEach(([key, value]) => {
                if (typeof value === 'string' && value) {
                    serialized[key] = value;
                }
            });
            return serialized;
        };

        const buildBackendState = (snapshot) => ({
            messages: (snapshot.messages || []).map((msg) => ({
                role: msg.role,
                content: msg.content
            })),
            software_requirement: snapshot.editRequirement || snapshot.originalRequirement || '',
            prd_content: snapshot.prdContent || '',
            task_plan: snapshot.codePlanData || snapshot.htmlPlanData || null,
            waiting_for_feedback: Boolean(
                snapshot.showRequirementConfirm || snapshot.showPrdFeedback || snapshot.showManualConfirm
            ),
            state: {
                current_step: snapshot.currentStep || 1
            }
        });

        const buildSessionSnapshot = () => {
            const snapshot = buildDefaultSnapshot(sessionId.value);
            Object.entries(persistedStateRefs).forEach(([key, stateRef]) => {
                snapshot[key] = cloneSerializable(stateRef.value);
            });

            snapshot.version = STORAGE_VERSION;
            snapshot.sessionId = sessionId.value;
            snapshot.manualImages = serializeManualImages();
            snapshot.currentPrdConfirmedMessageId = currentPrdConfirmedMessage.value?.id ?? null;
            snapshot.currentPrdDetailMessageId = currentPrdDetailMessage.value?.id ?? null;
            snapshot.currentCodeGeneratingMessageId = currentCodeGeneratingMessage.value?.id ?? null;
            snapshot.currentApplicationFormMessageId = currentApplicationFormMessage.value?.id ?? null;
            return snapshot;
        };

        const persistSnapshotLocally = (snapshot) => {
            const serialized = JSON.stringify(snapshot);
            writeStorageValue(LAST_SNAPSHOT_KEY, serialized);
            writeStorageValue(getSessionSnapshotKey(snapshot.sessionId), serialized);
        };

        const removeStoredSnapshot = (targetSessionId) => {
            if (!targetSessionId) {
                return;
            }

            writeStorageValue(getSessionSnapshotKey(targetSessionId), null);

            const lastSnapshotRaw = readStorageValue(LAST_SNAPSHOT_KEY);
            if (!lastSnapshotRaw) {
                return;
            }

            try {
                const parsed = JSON.parse(lastSnapshotRaw);
                if (parsed?.sessionId === targetSessionId) {
                    writeStorageValue(LAST_SNAPSHOT_KEY, null);
                }
            } catch (error) {
                console.warn('清理本地快照失败:', error);
            }
        };

        const readStoredSnapshot = (targetSessionId = sessionId.value) => {
            const keys = [];
            if (targetSessionId) {
                keys.push(getSessionSnapshotKey(targetSessionId));
            }
            keys.push(LAST_SNAPSHOT_KEY);

            for (const key of keys) {
                const rawValue = readStorageValue(key);
                if (!rawValue) {
                    continue;
                }

                try {
                    const parsed = JSON.parse(rawValue);
                    if (parsed && typeof parsed === 'object') {
                        return parsed;
                    }
                } catch (error) {
                    console.warn('解析本地快照失败:', error);
                }
            }

            return null;
        };

        const normalizeMessageForDisplay = (message) => {
            const normalized = {
                ...message,
                isStreaming: false
            };

            if (normalized.role === 'assistant' && !normalized.toolName) {
                normalized.displayContent = normalized.displayContent || parseMarkdown(normalized.content || '');
            }

            return normalized;
        };

        const applySessionSnapshot = (snapshot) => {
            const merged = {
                ...buildDefaultSnapshot(snapshot?.sessionId || sessionId.value),
                ...(snapshot || {})
            };

            isRestoringSession.value = true;
            sessionId.value = merged.sessionId || createSessionId();
            writeStorageValue(CURRENT_SESSION_KEY, sessionId.value);
            updateResumeStatus({});

            Object.entries(persistedStateRefs).forEach(([key, stateRef]) => {
                stateRef.value = cloneSerializable(merged[key]);
            });

            messages.value = Array.isArray(merged.messages) && merged.messages.length
                ? merged.messages.map(normalizeMessageForDisplay)
                : createInitialMessages();
            manualImages.value = merged.manualImages && typeof merged.manualImages === 'object'
                ? cloneSerializable(merged.manualImages)
                : {};

            const messageMap = new Map(messages.value.map((msg) => [msg.id, msg]));
            currentPrdConfirmedMessage.value = messageMap.get(merged.currentPrdConfirmedMessageId) || null;
            currentPrdDetailMessage.value = messageMap.get(merged.currentPrdDetailMessageId) || null;
            currentCodeGeneratingMessage.value = messageMap.get(merged.currentCodeGeneratingMessageId) || null;
            currentApplicationFormMessage.value = messageMap.get(merged.currentApplicationFormMessageId) || null;

            showPrdDetail.value = Boolean(showPrdDetail.value && currentPrdDetailMessage.value);
            showManualDetail.value = Boolean(showManualDetail.value && currentPrdDetailMessage.value);
            showCodePlanDetail.value = Boolean(showCodePlanDetail.value && currentCodeGeneratingMessage.value);

            selectedModel.value = 'gpt-5.4';
            messageId.value = getNextMessageId(messages.value);
            isLoading.value = false;
            isSubmitting.value = false;
            isPrdSubmitting.value = false;
            prdRegenerating.value = Boolean(merged.waitingForNewPrd && merged.showPrdCompare);
            isManualSubmitting.value = false;
            manualRegenerating.value = Boolean(merged.waitingForNewManual);
            htmlRegenerating.value = Boolean(
                currentPrdDetailMessage.value?.selectedStep === 1
                && currentPrdDetailMessage.value?.steps?.[1]?.status === 'in-progress'
            );
            htmlGenerating.value = htmlRegenerating.value;
            dragOver.value = false;
            uploadedFiles.value = [];

            const appliedSnapshot = buildSessionSnapshot();
            lastSavedSnapshot = JSON.stringify(appliedSnapshot);
            persistSnapshotLocally(appliedSnapshot);

            setTimeout(() => {
                isRestoringSession.value = false;
                scrollToBottom();
            }, 0);
        };

        const refreshHistoryRecords = async () => {
            try {
                const response = await fetch('/api/history');
                if (!response.ok) {
                    throw new Error('加载历史记录失败');
                }

                const data = await response.json();
                historyRecords.value = (data.records || []).map((item) => ({
                    sessionId: item.session_id,
                    title: item.title || '未命名会话',
                    time: formatHistoryTime(item.updated_at),
                    updatedAt: item.updated_at,
                    currentStep: item.current_step || 1,
                    titleLocked: Boolean(item.title_locked)
                }));
            } catch (error) {
                console.error('加载历史记录失败:', error);
            }
        };

        const persistSessionSnapshot = async ({ force = false, notify = false } = {}) => {
            if (!sessionId.value || isRestoringSession.value) {
                return;
            }

            const snapshot = buildSessionSnapshot();
            const serialized = JSON.stringify(snapshot);
            persistSnapshotLocally(snapshot);

            if (!force && serialized === lastSavedSnapshot) {
                return;
            }

            try {
                const response = await fetch('/api/session/save', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({
                        session_id: sessionId.value,
                        title: buildSessionTitle(snapshot.messages),
                        snapshot,
                        backend_state: buildBackendState(snapshot)
                    })
                });

                if (!response.ok) {
                    throw new Error('保存失败');
                }

                lastSavedSnapshot = serialized;
                await refreshHistoryRecords();

                if (notify) {
                    addMessage('assistant', '当前会话已保存到历史记录。');
                }
            } catch (error) {
                console.error('保存会话失败:', error);
                if (notify) {
                    addMessage('assistant', `保存失败: ${error.message}`);
                }
            }
        };

        const scheduleSessionPersistence = (delay = 800) => {
            if (isRestoringSession.value) {
                return;
            }

            if (persistenceTimer) {
                persistenceQueued = true;
                return;
            }

            persistenceTimer = setTimeout(async () => {
                persistenceTimer = null;
                await persistSessionSnapshot();
                if (persistenceQueued) {
                    persistenceQueued = false;
                    scheduleSessionPersistence(delay);
                }
            }, delay);
        };

        const restorePersistedSession = async () => {
            let restored = false;
            const localSnapshot = readStoredSnapshot(sessionId.value);

            if (localSnapshot) {
                applySessionSnapshot(localSnapshot);
                restored = true;
            } else {
                try {
                    const response = await fetch(`/api/session/${encodeURIComponent(sessionId.value)}`);
                    if (response.ok) {
                        const data = await response.json();
                        applySessionSnapshot({
                            ...(data.snapshot || {}),
                            sessionId: data.session_id || sessionId.value
                        });
                        restored = true;
                    }
                } catch (error) {
                    console.error('恢复会话失败:', error);
                }
            }

            await refreshHistoryRecords();
            await fetchResumeStatus(sessionId.value);

            if (!restored) {
                lastSavedSnapshot = JSON.stringify(buildSessionSnapshot());
            }
        };

        const fetchResumeStatus = async (targetSessionId = sessionId.value) => {
            try {
                const response = await fetch(`/api/session/${encodeURIComponent(targetSessionId)}/resume-status`);
                if (!response.ok) {
                    throw new Error('获取续跑状态失败');
                }

                const data = await response.json();
                if (targetSessionId === sessionId.value) {
                    updateResumeStatus(data);
                }
                return data;
            } catch (error) {
                console.error('获取续跑状态失败:', error);
                if (targetSessionId === sessionId.value) {
                    updateResumeStatus({});
                }
                return null;
            }
        };

        const createContinuationMessage = () => {
            const aiMessageId = messageId.value++;
            messages.value.push({
                id: aiMessageId,
                role: 'assistant',
                content: '',
                displayContent: '',
                isStreaming: true,
                toolName: ''
            });
            scrollToBottom();
            return aiMessageId;
        };

        const continueSessionTask = async ({ targetSessionId = sessionId.value, auto = false } = {}) => {
            if (isResumingTask.value) {
                return false;
            }

            const status = await fetchResumeStatus(targetSessionId);
            if (!status) {
                return false;
            }

            if (status.waiting_for_input) {
                if (!auto) {
                    addMessage('assistant', '当前任务停在待确认步骤，直接在页面继续填写或确认即可。');
                }
                return false;
            }

            if (!status.can_continue) {
                if (!auto) {
                    addMessage('assistant', '当前没有可继续执行的未完成任务。');
                }
                return false;
            }

            isResumingTask.value = true;
            isLoading.value = true;
            const aiMessageId = createContinuationMessage();

            try {
                const response = await fetchWithSession('/api/session/continue', {
                    method: 'POST'
                }, { session_id: targetSessionId });

                if (!response.ok || !response.body) {
                    throw new Error('继续任务失败');
                }

                const reader = response.body.getReader();
                const decoder = new TextDecoder('utf-8');
                let buffer = '';

                while (true) {
                    const { done, value } = await reader.read();
                    if (value) {
                        buffer += decoder.decode(value, { stream: true });
                    }

                    const sseMessages = buffer.split('\n\n');
                    buffer = sseMessages.pop();

                    for (const msg of sseMessages) {
                        if (!msg.startsWith('data:')) continue;
                        const dataStr = msg.slice(5).trim();
                        if (!dataStr) continue;

                        try {
                            const data = JSON.parse(dataStr);
                            handleStreamEvent(data, 'CONTINUE', aiMessageId);
                        } catch (error) {
                            console.error('继续任务时解析流事件失败:', error);
                        }
                    }

                    if (done) break;
                }

                const msgIndex = messages.value.findIndex((msg) => msg.id === aiMessageId);
                if (msgIndex !== -1 && !messages.value[msgIndex].content && !messages.value[msgIndex].toolName) {
                    messages.value.splice(msgIndex, 1);
                }
            } catch (error) {
                const msgIndex = messages.value.findIndex((msg) => msg.id === aiMessageId);
                if (msgIndex !== -1 && !messages.value[msgIndex].content) {
                    messages.value.splice(msgIndex, 1);
                }
                addMessage('assistant', `继续任务失败: ${error.message}`);
                return false;
            } finally {
                isResumingTask.value = false;
                isLoading.value = false;
                await fetchResumeStatus(targetSessionId);
            }

            return true;
        };

        window.addEventListener('beforeunload', () => {
            if (!sessionId.value || isRestoringSession.value) {
                return;
            }
            persistSnapshotLocally(buildSessionSnapshot());
        });

        const scrollToBottom = (containerId = 'chat-container') => {
            const container = document.getElementById(containerId);
            if (container && !userScrolledMap[containerId]) {
                setTimeout(() => {
                    container.scrollTop = container.scrollHeight;
                    lastScrollTopMap[containerId] = container.scrollTop;
                }, 100);
            }
        };

        const handleContainerScroll = (event) => {
            const container = event.target;
            const containerId = container.id || (container.closest('.prd-detail-container') ? 'detail-container' : 'unknown');
            // 注意：由于部分容器没有ID，我们根据类名或上下文判断

            const currentScrollTop = container.scrollTop;
            const isNearBottom = container.scrollHeight - container.scrollTop - container.clientHeight < 50;

            // 检测用户是否向上滚动（离开底部）
            if (currentScrollTop < (lastScrollTopMap[containerId] || 0) && !isNearBottom) {
                userScrolledMap[containerId] = true;
            }

            // 如果用户滚动到接近底部，重置状态
            if (isNearBottom) {
                userScrolledMap[containerId] = false;
            }

            lastScrollTopMap[containerId] = currentScrollTop;
        };

        const parseMarkdown = (text) => {
            if (!text || typeof text !== 'string') {
                return '';
            }
            // 兼容旧格式图片路径：将 /static/save/ 替换为 /save/
            // 因为FastAPI的 /static 挂载会拦截 /static/save/ 请求，导致图片404
            text = text.replace(/!\[([^\]]*)\]\(\/static\/save\//g, '![$1](/save/');
            
            // 简单的 Markdown 解析作为 fallback
            const simpleParse = (txt) => {
                return txt
                    .replace(/^# (.*$)/gm, '<h1>$1</h1>')
                    .replace(/^## (.*$)/gm, '<h2>$1</h2>')
                    .replace(/^### (.*$)/gm, '<h3>$1</h3>')
                    .replace(/^#### (.*$)/gm, '<h4>$1</h4>')
                    .replace(/\*\*(.*)\*\*/g, '<strong>$1</strong>')
                    .replace(/\*(.*)\*/g, '<em>$1</em>')
                    .replace(/`([^`]+)`/g, '<code>$1</code>')
                    .replace(/\[IMAGE_MASK\]/g, '<span class="image-mask-indicator"><i class="fas fa-image"></i> 图片占位符</span>')
                    .replace(/\n/g, '<br>');
            };

            if (typeof marked !== 'undefined') {
                // 使用同步方式解析 markdown，保持一致的配置
                try {
                    const result = marked.parse(text, {
                        async: false,
                        breaks: true,
                        gfm: true
                    });
                    return result || simpleParse(text);
                } catch (e) {
                    console.error('Markdown parse error:', e);
                    return simpleParse(text);
                }
            }
            return simpleParse(text);
        };
        
        const displayCodeManual = (code) => {
            if (!code || typeof code !== 'string') {
                return '';
            }
            
            // 按文件分割代码内容
            const fileBlocks = code.split(/(?=\/\/ File: )/);
            let html = '';
            
            fileBlocks.forEach(block => {
                if (!block.trim()) return;
                
                // 提取文件名
                const fileMatch = block.match(/^\/\/ File: (.+)$/m);
                const fileName = fileMatch ? fileMatch[1].trim() : 'Unknown';
                
                // 提取文件内容（去掉 // File: 行）
                let fileContent = block.replace(/^\/\/ File: .+\n?/m, '').trim();
                
                // HTML 转义
                fileContent = fileContent
                    .replace(/&/g, '&amp;')
                    .replace(/</g, '&lt;')
                    .replace(/>/g, '&gt;')
                    .replace(/"/g, '&quot;')
                    .replace(/'/g, '&#039;');
                
                // 生成文件块 HTML
                html += `
                    <div style="margin-bottom: 30px; border: 1px solid #e2e8f0; border-radius: 12px; overflow: hidden;">
                        <div style="background: #1e293b; color: #e2e8f0; padding: 12px 20px; font-family: 'Courier New', monospace; font-size: 14px; font-weight: 600; display: flex; align-items: center; gap: 10px;">
                            <i class="fas fa-file-code" style="color: #38bdf8;"></i>
                            ${fileName}
                        </div>
                        <pre style="background: #f8fafc; padding: 20px; margin: 0; overflow-x: auto; font-family: 'Courier New', monospace; font-size: 13px; line-height: 1.6;"><code>${fileContent}</code></pre>
                    </div>
                `;
            });
            
            return html || `<pre style="background: #f8fafc; padding: 20px; border-radius: 8px; overflow-x: auto; font-family: 'Courier New', monospace; font-size: 14px; line-height: 1.5;"><code>${code.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#039;')}</code></pre>`;
        };


        const addMessage = (role, content, isStreaming = false, toolName = '') => {
            const id = messageId.value++;
            const displayContent = role === 'assistant' ? '' : content;

            messages.value.push({
                id: id,
                role: role,
                content: content,
                displayContent: displayContent,
                isStreaming: isStreaming,
                toolName: toolName
            });

            scrollToBottom();

            // 如果是流式输出，启动打字机效果
            if (isStreaming && role === 'assistant') {
                const message = messages.value[messages.value.length - 1];
                streamMessage(message, content);
            } else if (role === 'assistant') {
                // 非流式但需要Markdown解析
                const message = messages.value[messages.value.length - 1];
                message.displayContent = parseMarkdown(content);
            }
            return id;
        };

        const generateApplicationForm = async (oldMsg) => {
            isSubmitting.value = true;
            isLoading.value = true;
            applicationFormMd.value = ''; // 重置流式内容
            applicationFormData.value = null;

            // 1. 创建新气泡
            const newMsgId = addMessage('assistant', '正在为您智能合成软著申报申请表...');
            const newMsg = messages.value.find(m => m.id === newMsgId);
            if (newMsg) {
                newMsg.selectedStep = 0;
                newMsg.steps = [
                    { name: '生成申请表信息', status: 'in-progress', icon: 'fa-table', content: '' },
                    { name: '完整申请表', status: 'pending', icon: 'fa-file-signature', content: '' }
                ];
                newMsg.toolName = '申请表生成';
                currentApplicationFormMessage.value = newMsg;
            }

            try {
                // 2. 调用后端
                const response = await fetchWithSession('/api/prd/feedback', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ action: 'ACCEPT', content: '' })
                });
                console.log('Application form generation triggered');
            } catch (error) {
                console.error('Failed to trigger application form generation:', error);
                if (newMsg) newMsg.content = '申请表合成失败，请重试。';
            } finally {
                isSubmitting.value = false;
            }
        };

        // 流式消息处理函数
        const streamMessage = async (message, fullContent) => {
            // 确保消息对象有正确的初始状态
            message.isStreaming = true;
            message.displayContent = '';

            // 先解析Markdown内容
            const parsedContent = parseMarkdown(fullContent);
            const chars = parsedContent.split(''); // 拆分为单个字符
            let currentIndex = 0;

            // 找到消息在messages数组中的索引
            const messageIndex = messages.value.findIndex(m => m.id === message.id);
            if (messageIndex === -1) return;

            // 使用setInterval代替while循环，确保Vue能追踪到变化
            const typingInterval = setInterval(() => {
                // 再次检查消息是否还存在
                const currentMsgIndex = messages.value.findIndex(m => m.id === message.id);
                if (currentMsgIndex === -1 || !messages.value[currentMsgIndex]) {
                    clearInterval(typingInterval);
                    return;
                }

                if (currentIndex >= chars.length) {
                    clearInterval(typingInterval);
                    // 更新isStreaming状态
                    messages.value[currentMsgIndex].isStreaming = false;
                    return;
                }

                // 随机每次显示1-3个字符
                const charsToAdd = Math.min(Math.floor(Math.random() * 3) + 1, chars.length - currentIndex);
                const newChars = chars.slice(currentIndex, currentIndex + charsToAdd).join('');

                // 直接更新messages数组中的对象，确保Vue能检测到变化
                messages.value[currentMsgIndex].displayContent += newChars;
                currentIndex += charsToAdd;

                // 滚动到底部
                scrollToBottom();
            }, 50); // 固定间隔时间，提高稳定性
        };

        const handleKeyPress = (event) => {
            if (event.key === 'Enter' && !event.shiftKey) {
                event.preventDefault();
                sendMessage();
            }
        };

        const toggleReadonlyRequirement = (requirementContent) => {
            readonlyRequirementContent.value = requirementContent;
            showReadonlyRequirement.value = !showReadonlyRequirement.value;
        };

        const toggleCoordinateMessage = (coordinateContent) => {
            coordinateMessageContent.value = coordinateContent;
            showCoordinateMessage.value = !showCoordinateMessage.value;
        };

        const sendMessage = async () => {
            const content = inputText.value.trim();
            if (!content) return;

            addMessage('user', content);
            inputText.value = '';
            isLoading.value = true;

            // 创建一个新的AI消息用于流式输出
            const aiMessageId = messageId.value++;
            const aiMessage = {
                id: aiMessageId,
                role: 'assistant',
                content: '',
                displayContent: '',
                isStreaming: true,
                toolName: ''
            };
            messages.value.push(aiMessage);
            scrollToBottom();

            try {
                const response = await fetchWithSession('/api/chat', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({
                        messages: messages.value.filter(msg => msg.id !== aiMessageId).map(msg => ({
                            role: msg.role,
                            content: msg.content
                        })),
                        model: selectedModel.value
                    })
                });

                // 检查响应是否支持流式
                if (!response.body) {
                    throw new Error('Response body is null');
                }

                const reader = response.body.getReader();
                const decoder = new TextDecoder('utf-8');
                let buffer = '';
                let fullResponse = {};

                // 读取流式响应
                while (true) {
                    const { done, value } = await reader.read();

                    if (value) {
                        buffer += decoder.decode(value, { stream: true });
                    }

                    // 处理SSE格式的消息
                    const sseMessages = buffer.split('\n\n');
                    buffer = sseMessages.pop(); // 保留不完整的消息

                    for (const msg of sseMessages) {
                        if (!msg.startsWith('data:')) continue;

                        const dataStr = msg.slice(5).trim();
                        if (!dataStr) continue;

                        try {
                            const data = JSON.parse(dataStr);
                            console.log('Received stream data:', data);

                            // 处理不同类型的事件
                            // EventType.MSG_CHUNK = "msg_chunk"
                            if (data.event === 'msg_chunk') {
                                // 这是一个消息块
                                console.log('Received msg_chunk:', data);
                                if (data.data && data.data.content) {
                                    // 找到当前的AI消息
                                    const msgIndex = messages.value.findIndex(m => m.id === aiMessageId);
                                    console.log('Found message at index:', msgIndex, 'aiMessageId:', aiMessageId);
                                    if (msgIndex !== -1) {
                                        const currentMsg = messages.value[msgIndex];
                                        // 如果有toolName，忽略msg_chunk事件，保持工具调用界面
                                        if (!currentMsg.toolName) {
                                            // 流式更新：先更新内容
                                            currentMsg.content += data.data.content;
                                            // 流式显示时，实时编译Markdown
                                            currentMsg.displayContent = parseMarkdown(currentMsg.content);
                                            // 自动滚动到底部（由userScrolled标志控制）
                                            scrollToBottom();
                                            console.log('Updated message content, new length:', currentMsg.content.length);
                                        }
                                    } else {
                                        console.error('Message not found for aiMessageId:', aiMessageId);
                                    }
                                }

                                // 检查是否是中断事件（需要显示需求确认对话框）
                                if (data.data && data.data.interrupt) {
                                    console.log('Received interrupt event, showing requirement confirmation dialog');

                                    // 隐藏加载条并停止流式显示
                                    isLoading.value = false;
                                    const msgIndex = messages.value.findIndex(m => m.id === aiMessageId);
                                    if (msgIndex !== -1) {
                                        const oldMsg = messages.value[msgIndex];
                                        // 如果有toolName，保持工具调用界面，只设置isStreaming为false
                                        oldMsg.isStreaming = false;
                                        if (!oldMsg.toolName) {
                                            oldMsg.displayContent = parseMarkdown(oldMsg.content);
                                        }
                                    }

                                    // 显示需求确认对话框
                                    if (data.data.requirement) {
                                        const requirementText = data.data.requirement;
                                        originalRequirement.value = requirementText;
                                        editRequirement.value = requirementText;
                                        requirementViewMode.value = 'preview';
                                        showRequirementConfirm.value = true;
                                        currentStep.value = 1;
                                        requirementGenerationComplete.value = true;
                                        console.log('显示需求确认窗口，需求内容:', requirementText);
                                    }
                                }
                            } else if (data.event === 'requirement_chunk') {
                                // 处理需求确认的流式输出
                                console.log('Received requirement_chunk:', data);
                                if (data.data && data.data.content) {
                                    // 流式更新需求确认文本
                                    editRequirement.value += data.data.content;
                                    if (!originalRequirement.value) {
                                        originalRequirement.value = data.data.content;
                                    } else {
                                        originalRequirement.value += data.data.content;
                                    }
                                    console.log('Updated requirement content, new length:', editRequirement.value.length);
                                }

                                // 检查是否需求确认完成
                                if (data.data && data.data.complete) {
                                    console.log('Requirement generation completed');
                                    requirementGenerationComplete.value = true;
                                    // 需求确认窗口已经在tool_call事件中显示
                                    console.log('需求确认内容生成完成，已显示为可编辑形式');
                                }
                            } else if (data.event === 'html_stream_chunk') {
                                // 规划进度由 phase_label 和 progress 决定
                                const chunkData = data.data;
                                const phase = chunkData.phase || '';
                                
                                console.log('【调试】收到 html_stream_chunk 事件:', chunkData);
                                
                                if (chunkData.progress !== undefined) {
                                    htmlGeneratingProgress.value = chunkData.progress;
                                }
                                if (chunkData.phase_label) {
                                    htmlPhaseLabelLive.value = chunkData.phase_label;
                                }
                                
                                // 处理代码生成和申请表生成的阶段事件
                                // 处理申请表生成开始事件
                                if (phase === 'form_generation_started') {
                                    console.log('【调试】收到 form_generation_started 事件，创建申请表气泡');
                                    // 创建申请表气泡
                                    const newMsgId = addMessage('assistant', '正在为您智能合成软著申报申请表...');
                                    console.log('【调试】申请表气泡已创建，消息ID:', newMsgId);
                                    const newMsg = messages.value.find(m => m.id === newMsgId);
                                    if (newMsg) {
                                        newMsg.selectedStep = 0;
                                        newMsg.steps = [
                                            { name: '生成申请表信息', status: 'in-progress', icon: 'fa-table', content: '' },
                                            { name: '完整申请表', status: 'pending', icon: 'fa-file-signature', content: '' }
                                        ];
                                        newMsg.toolName = '申请表生成';
                                        currentApplicationFormMessage.value = newMsg;
                                        console.log('【调试】申请表消息对象已设置:', newMsg);
                                    } else {
                                        console.error('【调试】未找到新创建的消息对象');
                                    }
                                }
                                
                                // 处理申请表生成完成事件
                                if (phase === 'form_generation_done') {
                                    console.log('收到 form_generation_done 事件');
                                    if (currentApplicationFormMessage.value) {
                                        const msg = currentApplicationFormMessage.value;
                                        if (msg.steps) {
                                            msg.steps[0].status = 'completed';
                                            msg.steps[1].status = 'in-progress';
                                            msg.selectedStep = 1;
                                        }
                                    }
                                }
                                
                                // 处理申请表生成最终完成事件
                                if (phase === 'form_generation_final') {
                                    console.log('收到 form_generation_final 事件');
                                    if (currentApplicationFormMessage.value) {
                                        const msg = currentApplicationFormMessage.value;
                                        if (msg.steps) {
                                            msg.steps[0].status = 'completed';
                                            msg.steps[1].status = 'completed';
                                            msg.selectedStep = 1;
                                            msg.content = '软著申请的全部材料已经生成完成，请按需下载。';
                                        }
                                    }
                                    
                                    // 创建任务完成提示气泡
                                    addMessage('assistant', '恭喜！软件著作权申请材料已经全部生成完成，包括：\n\n1. 软件需求规格说明书（PRD）\n2. 用户手册（带系统截图）\n3. 代码手册（核心代码提取）\n4. 软件著作权登记申请表\n\n您可以根据需要下载这些材料，用于软著申请。');
                                    
                                    // 重置流程状态，确保任务结束
                                    currentStep.value = 1;
                                    isLoading.value = false;
                                    isSubmitting.value = false;
                                    manualRegenerating.value = false;
                                    currentCodeGeneratingMessage.value = null;
                                    currentApplicationFormMessage.value = null;
                                }
                            } else if (data.event === 'tool_call') {
                                // 处理工具调用事件
                                console.log('Received tool_call event:', data);
                                const msgIndex = messages.value.findIndex(m => m.id === aiMessageId);
                                if (msgIndex !== -1) {
                                    const currentMsg = messages.value[msgIndex];
                                    // 保存原始工具名称
                                    currentMsg.originalToolName = data.data.tool_name;
                                    // 设置工具名称（使用映射的中文名称）
                                    currentMsg.toolName = toolNameMap[data.data.tool_name] || data.data.tool_name;
                                    // 确保消息处于流式状态
                                    currentMsg.isStreaming = true;
                                    // 清空内容，以便显示工具调用界面
                                    currentMsg.content = '';
                                    currentMsg.displayContent = '';
                                    // 保存完整的coordinate message信息
                                    if (data.data.tool_name === 'handoff_to_requirement_confirm') {
                                        // 保存完整的data对象，包括所有coordinate message信息
                                        currentMsg.coordinateMessage = JSON.stringify(data, null, 2);
                                    }
                                    if (data.data.tool_name === 'code_generation_started') {
                                        currentMsg.steps = [
                                            { name: '生成项目框架', status: 'in-progress', icon: 'fa-folder-tree', content: '' },
                                            { name: '生成核心源码', status: 'pending', icon: 'fa-code', content: '' },
                                            { name: '代码手册整理', status: 'pending', icon: 'fa-book-open', content: '' },
                                            { name: '生成完整手册', status: 'pending', icon: 'fa-file-alt', content: '' },
                                            { name: '生成申报申请表', status: 'pending', icon: 'fa-table', content: '' }
                                        ];
                                        currentCodeGeneratingMessage.value = currentMsg;
                                        showCodePlanDetail.value = true;
                                        showManualDetail.value = false;
                                        showPrdDetail.value = false;
                                    }
                                }

                                // 如果是需求确认工具，准备显示需求确认窗口
                                if (data.data.tool_name === 'handoff_to_requirement_confirm') {
                                    console.log('Handoff to requirement confirm tool called, preparing for requirement confirm window');
                                    // 清空之前的需求内容和状态
                                    editRequirement.value = '';
                                    originalRequirement.value = '';
                                    requirementConfirmed.value = false;
                                    requirementGenerationComplete.value = false;
                                    // 不要立即显示需求确认窗口，等待interrupt事件
                                }
                            } else if (data.event === 'msg_form' && data.data) {
                                console.log('收到 msg_form 事件:', data.data.type);

                                if (data.data.type === 'PRD') {
                                    currentStep.value = 2;
                                    prdContent.value = data.data.content;
                                    prdGenerateComplete.value = true;
                                    prdMessageId.value = aiMessageId; // 设置PRD消息ID
                                    showPrdFeedback.value = true;

                                    isLoading.value = false;
                                    const msgIndex = messages.value.findIndex(m => m.id === aiMessageId);
                                    if (msgIndex !== -1) {
                                        const oldMsg = messages.value[msgIndex];
                                        oldMsg.isStreaming = false;
                                        oldMsg.displayContent = parseMarkdown(oldMsg.content);
                                        // 保留toolName，以便工具调用显示不会消失
                                    }
                                } else if (data.data.type === 'MANUAL') {
                                    currentStep.value = 4;
                                    manualContent.value = data.data.content;
                                    imageMaskCount.value = data.data.image_mask_count || 0;
                                    imgDescriptions.value = data.data.img_descriptions || [];
                                    showManualConfirm.value = true;
                                    manualViewMode.value = 'preview';

                                    isLoading.value = false;
                                    const msgIndex = messages.value.findIndex(m => m.id === aiMessageId);
                                    if (msgIndex !== -1) {
                                        const oldMsg = messages.value[msgIndex];
                                        oldMsg.isStreaming = false;
                                        oldMsg.displayContent = parseMarkdown(oldMsg.content);
                                        // 保留toolName，以便工具调用显示不会消失
                                    }
                                } else if (data.data.type === 'PRD_COMPARE') {
                                    prdRegenerating.value = false;
                                    prdRegenerateComplete.value = true;
                                    originalPrd.value = data.data.original_prd;
                                    rewritePrd.value = data.data.content;
                                    showPrdCompare.value = true;
                                    showPrdFeedback.value = true;
                                    prdFeedback.value = '';
                                    addMessage('assistant', 'PRD文档已修改，请对比选择版本：');
                                } else if (data.data.type === 'HTML_PREVIEW') {
                                    htmlRegenerating.value = false;
                                    staticHtml.value = data.data.content;
                                    showHtmlPreview.value = true;
                                    showManualFeedback.value = false;
                                    addMessage('assistant', '说明书预览页面已生成，请查看预览效果：');
                                } else if (data.data.type === 'IMAGE_UPLOAD') {
                                    htmlRegenerating.value = false;
                                    manualRegenerating.value = false;
                                    showImageUpload.value = true;
                                    showHtmlPreview.value = false;
                                    addMessage('assistant', '请为您上传说明书所需的系统截图：');
                                } else if (data.data.type === 'MANUAL_FINAL') {
                                    // 最终手册生成完成（带图片）
                                    isLoading.value = false;
                                    const finalContent = data.data.content;

                                    // 同时更新 manualContent（带图片的最终版本）
                                    manualContent.value = finalContent;

                                    // 同时更新两个 message 对象中的 steps[3]
                                    const updateStep3 = (msg) => {
                                        if (msg && msg.steps && msg.steps[3]) {
                                            msg.steps[3].content = finalContent;
                                            msg.steps[3].status = 'completed';
                                            msg.steps[3].file_url = data.data.file_url;
                                            msg.selectedStep = 3;
                                        }
                                    };
                                    updateStep3(currentPrdDetailMessage.value);
                                    updateStep3(currentPrdConfirmedMessage.value);

                                    // 展示手册详情面板（主视图），而不是旧的幕式弹窗
                                    currentPrdDetailMessage.value = currentPrdConfirmedMessage.value;
                                    showManualDetail.value = true;
                                    showManualConfirm.value = false;
                                    manualViewMode.value = 'preview';

                                    addMessage('assistant', '恭喜！带图片的完整版用户手册已生成，请查看并操作。');
                                } else if (data.data.type === 'CODE_PLAN') {
                                    console.log('Main loop - Received CODE_PLAN:', data.data.content);
                                    // 开启代码规划侧边栏
                                    const planObj = data.data.content;
                                    codePlanData.value = planObj;
                                    selectedCodePlanTab.value = 0; // 重置到项目结构 Tab
                                    showCodePlanDetail.value = true;
                                    showManualDetail.value = false;
                                    showPrdDetail.value = false;
                                    
                                    // 关联当前消息，以便在代码生成过程中同步进度
                                    aiMessage.selectedStep = 0;
                                    aiMessage.codePlanData = planObj; // 将数据存储在消息对象中，防止丢失
                                    aiMessage.steps = [
                                        { name: '生成项目框架', status: 'in-progress', icon: 'fa-folder-tree', content: '' },
                                        { name: '生成核心源码', status: 'pending', icon: 'fa-code', content: '' },
                                        { name: '代码手册整理', status: 'pending', icon: 'fa-book-open', content: '' },
                                        { name: '生成完整手册', status: 'pending', icon: 'fa-file-alt', content: '' }
                                    ];
                                    currentCodeGeneratingMessage.value = aiMessage;
                                }
                            } else if (data.event_type === 'MSG_FINAL') {
                                // 这是最终消息
                                console.log('MSG_FINAL received:', data);
                                fullResponse = data;

                                // 标记流式结束
                                const finalMsgIndex = messages.value.findIndex(m => m.id === aiMessageId);
                                console.log('MSG_FINAL - message index:', finalMsgIndex, 'aiMessageId:', aiMessageId);
                                if (finalMsgIndex !== -1) {
                                    const oldMsg = messages.value[finalMsgIndex];
                                    oldMsg.isStreaming = false;
                                    oldMsg.displayContent = parseMarkdown(oldMsg.content);
                                    console.log('Set isStreaming to false in-place, content length:', oldMsg.content.length);
                                }

                                // 同时设置全局加载状态
                                isLoading.value = false;

                                // 检查是否是需求总结消息
                                if (data.content && data.content.includes('总结后任务要求如下')) {
                                    // 提取需求内容（去掉前缀）
                                    const requirementText = data.content.replace('总结后任务要求如下：\n\n', '');

                                    // 设置需求内容到编辑框
                                    originalRequirement.value = requirementText;
                                    editRequirement.value = requirementText;

                                    // 显示需求确认窗口
                                    showRequirementConfirm.value = true;
                                    console.log('显示需求确认窗口，需求内容:', requirementText);
                                }

                                // 检查是否有 Requirement 类型的 form_data（通过 MSG_FINAL 发送的需求确认）
                                if (data.form_data && data.form_data.type === 'Requirement') {
                                    // 需求确认阶段
                                    const requirementText = data.form_data.content;
                                    originalRequirement.value = requirementText;
                                    editRequirement.value = requirementText;
                                    showRequirementConfirm.value = true;
                                    currentStep.value = 1;
                                    showRequirementConfirm.value = true;
                                    console.log('显示需求确认窗口，需求内容:', requirementText);
                                }
                            } else if (data.event === 'error') {
                                console.error('收到后端错误事件 (Main Loop):', data.data?.message);
                                addMessage('assistant', `抱歉，生成过程中遇到了错误：${data.data?.message || '未知错误'}`);
                                isLoading.value = false;
                            }
                        } catch (e) {
                            console.error('Error parsing stream data:', e);
                            console.error('Raw data string:', dataStr);
                        }
                    }

                    if (done) {
                        console.log('Stream done, checking remaining buffer:', buffer);
                        // 处理剩余的 buffer
                        if (buffer && buffer.startsWith('data:')) {
                            const dataStr = buffer.slice(5).trim();
                            if (dataStr) {
                                try {
                                    const data = JSON.parse(dataStr);
                                    console.log('Processing remaining buffer data:', data);

                                    if (data.event_type === 'MSG_FINAL') {
                                        console.log('MSG_FINAL found in remaining buffer');
                                        const finalMsgIndex = messages.value.findIndex(m => m.id === aiMessageId);
                                        if (finalMsgIndex !== -1) {
                                            const oldMsg = messages.value[finalMsgIndex];
                                            oldMsg.isStreaming = false;
                                            oldMsg.displayContent = parseMarkdown(oldMsg.content);
                                            console.log('Set isStreaming to false from remaining buffer in-place');
                                        }
                                        isLoading.value = false;
                                    }
                                } catch (e) {
                                    console.error('Error parsing remaining buffer:', e);
                                }
                            }
                        }
                        break;
                    }
                }

            } catch (error) {
                // 移除处理中提示
                const messageIndex = messages.value.findIndex(m => m.id === aiMessageId);
                if (messageIndex !== -1) {
                    messages.value.splice(messageIndex, 1);
                }
                addMessage('assistant', `抱歉，发生了错误: ${error.message}`);
            } finally {
                isLoading.value = false;
            }
        };

        const getMessageById = (id) => messages.value.find((msg) => msg.id === id) || null;

        const findLatestMessage = (predicate) => {
            for (let index = messages.value.length - 1; index >= 0; index -= 1) {
                const candidate = messages.value[index];
                if (predicate(candidate)) {
                    return candidate;
                }
            }
            return null;
        };

        const ensurePrdWorkflowMessage = (fallbackMessageId = null) => {
            let msg = currentPrdConfirmedMessage.value;
            if (!msg?.steps?.length) {
                msg = findLatestMessage((candidate) => candidate?.originalToolName === 'prd_confirmed' && Array.isArray(candidate.steps));
            }
            if (!msg && fallbackMessageId !== null) {
                const fallbackMsg = getMessageById(fallbackMessageId);
                if (fallbackMsg?.steps?.length) {
                    msg = fallbackMsg;
                }
            }
            if (msg) {
                currentPrdConfirmedMessage.value = msg;
            }
            return msg;
        };

        const updatePrdWorkflowMessages = (mutator) => {
            const touched = new Set();
            [currentPrdConfirmedMessage.value, currentPrdDetailMessage.value].forEach((msg) => {
                if (!msg?.id || touched.has(msg.id)) {
                    return;
                }
                touched.add(msg.id);
                mutator(msg);
            });
        };

        const ensureCodeWorkflowMessage = (fallbackMessageId = null, createFromFallback = false) => {
            let msg = currentCodeGeneratingMessage.value;
            if (!msg?.steps?.length) {
                msg = findLatestMessage((candidate) => candidate?.originalToolName === 'code_generation_started' && Array.isArray(candidate.steps));
            }

            if (!msg && createFromFallback && fallbackMessageId !== null) {
                const fallbackMsg = getMessageById(fallbackMessageId);
                if (fallbackMsg) {
                    fallbackMsg.toolName = fallbackMsg.toolName || '代码文档生成';
                    fallbackMsg.originalToolName = fallbackMsg.originalToolName || 'code_generation_started';
                    fallbackMsg.steps = [
                        { name: '生成项目框架', status: 'in-progress', icon: 'fa-folder-tree', content: '' },
                        { name: '生成核心源码', status: 'pending', icon: 'fa-code', content: '' },
                        { name: '代码手册整理', status: 'pending', icon: 'fa-book-open', content: '' },
                        { name: '生成完整手册', status: 'pending', icon: 'fa-file-alt', content: '' }
                    ];
                    fallbackMsg.selectedStep = 0;
                    msg = fallbackMsg;
                }
            }

            if (msg && !Array.isArray(msg.steps)) {
                msg.steps = [
                    { name: '生成项目框架', status: 'in-progress', icon: 'fa-folder-tree', content: '' },
                    { name: '生成核心源码', status: 'pending', icon: 'fa-code', content: '' },
                    { name: '代码手册整理', status: 'pending', icon: 'fa-book-open', content: '' },
                    { name: '生成完整手册', status: 'pending', icon: 'fa-file-alt', content: '' }
                ];
                msg.selectedStep = 0;
            }

            if (msg) {
                currentCodeGeneratingMessage.value = msg;
            }
            return msg;
        };

        const ensureApplicationFormMessage = () => {
            let msg = currentApplicationFormMessage.value;
            if (!msg?.steps?.length) {
                msg = findLatestMessage((candidate) => candidate?.toolName === '申请表生成' && Array.isArray(candidate.steps));
            }
            if (msg) {
                currentApplicationFormMessage.value = msg;
            }
            return msg;
        };

        const createApplicationFormMessage = () => {
            const existingMsg = ensureApplicationFormMessage();
            if (existingMsg) {
                return existingMsg;
            }

            const newMsgId = addMessage('assistant', '正在为您智能合成软著申报申请表...');
            const newMsg = getMessageById(newMsgId);
            if (newMsg) {
                newMsg.selectedStep = 0;
                newMsg.steps = [
                    { name: '生成申请表信息', status: 'in-progress', icon: 'fa-table', content: '' },
                    { name: '完整申请表', status: 'pending', icon: 'fa-file-signature', content: '' }
                ];
                newMsg.toolName = '申请表生成';
                currentApplicationFormMessage.value = newMsg;
            }
            return newMsg;
        };

        const appendAssistantStreamContent = (aiMessageId, content) => {
            if (!aiMessageId || !content) {
                return;
            }

            const currentMsg = getMessageById(aiMessageId);
            if (!currentMsg || currentMsg.toolName) {
                return;
            }

            currentMsg.content += content;
            currentMsg.displayContent = parseMarkdown(currentMsg.content);
            scrollToBottom();
        };

        const routeStreamChunkToPanels = (content) => {
            if (!content) {
                return false;
            }

            if (showPrdFeedback.value && currentStep.value === 2 && !showPrdCompare.value) {
                prdContent.value += content;
                scrollToBottom('prd-scroll-container');
                return true;
            }

            if (showPrdCompare.value || waitingForNewPrd.value || prdRegenerating.value) {
                rewritePrd.value += content;
                scrollToBottom('prd-rewrite-scroll');
                return true;
            }

            if (manualRegenerating.value || waitingForNewManual.value || showManualVersionSelect.value) {
                manualRegenerating.value = true;
                showManualVersionSelect.value = false;
                currentPrdDetailMessage.value = ensurePrdWorkflowMessage() || currentPrdDetailMessage.value;
                showManualDetail.value = true;
                showPrdDetail.value = false;
                showCodePlanDetail.value = false;
                newManualContent.value += content;
                scrollToBottom('manual-new-scroll');
                return true;
            }

            const prdMsg = ensurePrdWorkflowMessage();
            const inProgressIndex = prdMsg?.steps?.findIndex((step) => step.status === 'in-progress') ?? -1;
            if (prdMsg && inProgressIndex === 0) {
                currentPrdDetailMessage.value = prdMsg;
                showManualDetail.value = true;
                showPrdDetail.value = false;
                showCodePlanDetail.value = false;
                updatePrdWorkflowMessages((msg) => {
                    if (!msg.steps?.[0]) {
                        return;
                    }
                    msg.selectedStep = 0;
                    msg.steps[0].content = `${msg.steps[0].content || ''}${content}`;
                });
                manualContent.value = currentPrdConfirmedMessage.value?.steps?.[0]?.content || manualContent.value;
                scrollToBottom('detail-container');
                return true;
            }

            return false;
        };

        const handleStreamEvent = (data, action = null, aiMessageId = null) => {
            if (data.event === 'msg_chunk') {
                const chunkContent = data.data?.content || '';
                const handledByPanel = routeStreamChunkToPanels(chunkContent);
                if (!handledByPanel) {
                    appendAssistantStreamContent(aiMessageId, chunkContent);
                }

                if (data.data?.interrupt) {
                    isLoading.value = false;
                    const currentMsg = getMessageById(aiMessageId);
                    if (currentMsg) {
                        currentMsg.isStreaming = false;
                        if (!currentMsg.toolName) {
                            currentMsg.displayContent = parseMarkdown(currentMsg.content);
                        }
                    }

                    if (data.data.requirement) {
                        originalRequirement.value = data.data.requirement;
                        editRequirement.value = data.data.requirement;
                        requirementViewMode.value = 'preview';
                        showRequirementConfirm.value = true;
                        currentStep.value = 1;
                        requirementGenerationComplete.value = true;
                    }
                }
            } else if (data.event === 'requirement_chunk') {
                if (data.data?.content) {
                    editRequirement.value += data.data.content;
                    originalRequirement.value = originalRequirement.value
                        ? `${originalRequirement.value}${data.data.content}`
                        : data.data.content;
                }

                if (data.data?.complete) {
                    requirementGenerationComplete.value = true;
                }
            } else if (data.event === 'imgs_parsed' && data.data?.img_descriptions) {
                if (manualRegenerating.value || waitingForNewManual.value) {
                    newImgDescriptions.value = data.data.img_descriptions;
                } else {
                    imgDescriptions.value = data.data.img_descriptions;
                    imageMaskCount.value = data.data.img_descriptions.length;
                }
            } else if (data.event === 'html_plan_ready' && data.data) {
                htmlPlanData.value = data.data;
                htmlStepsCompleted.value = 0;
                htmlStepsCurrent.value = 0;
                showPlanDetail.value = true;
            } else if (data.event === 'tool_call' && data.data) {
                const currentMsg = getMessageById(aiMessageId);
                if (currentMsg) {
                    currentMsg.originalToolName = data.data.tool_name;
                    currentMsg.toolName = toolNameMap[data.data.tool_name] || data.data.tool_name;
                    currentMsg.isStreaming = true;
                    currentMsg.content = '';
                    currentMsg.displayContent = '';

                    if (data.data.tool_name === 'handoff_to_requirement_confirm') {
                        currentMsg.coordinateMessage = JSON.stringify(data, null, 2);
                    }
                }

                if (data.data.tool_name === 'handoff_to_requirement_confirm') {
                    editRequirement.value = '';
                    originalRequirement.value = '';
                    requirementConfirmed.value = false;
                    requirementGenerationComplete.value = false;
                }

                if (data.data.tool_name === 'code_generation_started') {
                    const codeMsg = ensureCodeWorkflowMessage(aiMessageId, true);
                    if (codeMsg) {
                        showCodePlanDetail.value = true;
                        showManualDetail.value = false;
                        showPrdDetail.value = false;
                    }
                }
            } else if (data.event === 'html_stream_chunk' && data.data) {
                const chunkData = data.data;
                const phase = chunkData.phase || '';
                const phaseLabel = chunkData.phase_label || '';
                const codeMsg = ensureCodeWorkflowMessage();
                const isCodeFlow = Boolean(codeMsg || showCodePlanDetail.value);

                if (phase === 'starting') {
                    codeExtractionFrontendProgress.value = 0;
                    codeExtractionBackendProgress.value = 0;
                    codeExtractionMergeProgress.value = 0;
                    codeGenProgress.value = 0;
                }

                if (isCodeFlow) {
                    showCodePlanDetail.value = Boolean(codeMsg);
                    showManualDetail.value = false;
                    showPrdDetail.value = false;
                    if (chunkData.progress !== undefined) codeGenProgress.value = chunkData.progress;
                    if (chunkData.frontend_progress !== undefined) codeExtractionFrontendProgress.value = chunkData.frontend_progress;
                    if (chunkData.backend_progress !== undefined) codeExtractionBackendProgress.value = chunkData.backend_progress;
                    if (chunkData.merge_progress !== undefined) codeExtractionMergeProgress.value = chunkData.merge_progress;
                    if (phaseLabel) codeGenPhaseLabel.value = phaseLabel;
                } else {
                    const prdMsg = ensurePrdWorkflowMessage();
                    if (prdMsg) {
                        currentPrdDetailMessage.value = prdMsg;
                        showManualDetail.value = true;
                        showPrdDetail.value = false;
                        showCodePlanDetail.value = false;
                        prdMsg.selectedStep = 1;
                    }
                    htmlGenerating.value = true;
                    htmlRegenerating.value = true;
                    if (chunkData.progress !== undefined) htmlGeneratingProgress.value = chunkData.progress;
                    if (phaseLabel) htmlPhaseLabelLive.value = phaseLabel;
                }

                if (phase === 'planning_done') {
                    htmlGeneratingProgress.value = 50;
                }

                if (phase === 'framework_done' || phase === 'generation_started') {
                    if (codeMsg?.steps?.[1]) {
                        codeMsg.steps[0].status = 'completed';
                        codeMsg.steps[1].status = 'in-progress';
                        codeMsg.selectedStep = 1;
                    }
                } else if (phase === 'generation_done') {
                    if (codeMsg?.steps?.[2]) {
                        codeMsg.steps[1].status = 'completed';
                        codeMsg.steps[2].status = 'in-progress';
                        codeMsg.selectedStep = 2;
                    }
                } else if (phase === 'extracting') {
                    if (codeMsg?.steps?.[2] && codeMsg.selectedStep < 2) {
                        codeMsg.steps[1].status = 'completed';
                        codeMsg.steps[2].status = 'in-progress';
                        codeMsg.selectedStep = 2;
                    }
                } else if (phase === 'refining_done') {
                    if (codeMsg?.steps?.[3]) {
                        codeMsg.steps[2].status = 'completed';
                        codeMsg.steps[3].status = 'in-progress';
                        codeMsg.selectedStep = 3;
                    }
                } else if (phase === 'manual_done') {
                    codeGenProgress.value = 100;
                    codeExtractionFrontendProgress.value = 100;
                    codeExtractionBackendProgress.value = 100;
                    codeExtractionMergeProgress.value = 100;
                    if (codeMsg?.steps?.[3]) {
                        codeMsg.steps[2].status = 'completed';
                        codeMsg.steps[3].status = 'completed';
                        codeMsg.selectedStep = 3;
                    }
                } else if (phase === 'form_generation_started') {
                    createApplicationFormMessage();
                } else if (phase === 'form_generation_done') {
                    const formMsg = ensureApplicationFormMessage();
                    if (formMsg?.steps?.[1]) {
                        formMsg.steps[0].status = 'completed';
                        formMsg.steps[1].status = 'in-progress';
                        formMsg.selectedStep = 1;
                    }
                } else if (phase === 'form_generation_final') {
                    const formMsg = ensureApplicationFormMessage();
                    if (formMsg?.steps?.[1]) {
                        formMsg.steps[0].status = 'completed';
                        formMsg.steps[1].status = 'completed';
                        formMsg.selectedStep = 1;
                        formMsg.content = '软著申请的全部材料已经生成完成，请按需下载。';
                    }
                    addMessage('assistant', '恭喜！软件著作权申请材料已经全部生成完成，包括：\n\n1. 软件需求规格说明书（PRD）\n2. 用户手册（带系统截图）\n3. 代码手册（核心代码提取）\n4. 软件著作权登记申请表\n\n您可以根据需要下载这些材料，用于软著申请。');
                    currentStep.value = 1;
                    isLoading.value = false;
                }

                if (phase === 'solving') {
                    const match = phaseLabel.match(/\[(\d+)\/\d+\]/);
                    if (match) {
                        const currentIdx = parseInt(match[1], 10) - 1;
                        htmlStepsCurrent.value = currentIdx;
                        if (htmlPlanData.value?.steps?.length) {
                            const total = htmlPlanData.value.steps.length;
                            const stepProgress = 50 / total;
                            htmlGeneratingProgress.value = Math.floor(50 + (currentIdx * stepProgress) + (stepProgress / 2));
                        }
                    }
                }

                if (phase === 'step_done' && chunkData.step_index !== undefined) {
                    const completedNum = chunkData.steps_completed || (htmlStepsCompleted.value + 1);
                    htmlStepsCompleted.value = completedNum;
                    htmlStepsCurrent.value = completedNum;
                }

                if (chunkData.content) {
                    staticHtml.value += chunkData.content;
                    const prdMsg = ensurePrdWorkflowMessage();
                    if (prdMsg?.steps?.[1]) {
                        currentPrdDetailMessage.value = prdMsg;
                        showManualDetail.value = true;
                        showPrdDetail.value = false;
                        showCodePlanDetail.value = false;
                        updatePrdWorkflowMessages((msg) => {
                            if (!msg.steps?.[1]) {
                                return;
                            }
                            msg.steps[1].content = staticHtml.value;
                            msg.steps[1].status = 'in-progress';
                            msg.selectedStep = 1;
                        });
                    }
                    scrollToBottom('detail-container');
                }
            } else if (data.event === 'form_chunk' && data.data) {
                const formMsg = ensureApplicationFormMessage();
                if (formMsg?.steps?.[0]) {
                    formMsg.steps[0].content = `${formMsg.steps[0].content || ''}${data.data.content}`;
                }
                applicationFormMd.value += data.data.content;
                scrollToBottom('detail-container');
            } else if (data.event === 'msg_form' && data.data) {
                const formData = data.data;

                if (formData.type === 'PRD') {
                    currentStep.value = 2;
                    prdContent.value = formData.content;
                    prdGenerateComplete.value = true;
                    showPrdFeedback.value = true;
                    showPrdCompare.value = false;
                    waitingForNewPrd.value = false;
                    if (aiMessageId) {
                        prdMessageId.value = aiMessageId;
                    }
                    isLoading.value = false;
                } else if (formData.type === 'MANUAL') {
                    if (manualRegenerating.value || waitingForNewManual.value || showManualVersionSelect.value) {
                        if (waitingForNewManual.value) {
                            waitingForNewManual.value = false;
                            showManualFeedback.value = false;
                            showManualEdit.value = false;
                            manualFeedback.value = '';
                        } else {
                            imageMaskCount.value = formData.image_mask_count || 0;
                            imgDescriptions.value = formData.img_descriptions || [];
                            newImgDescriptions.value = formData.img_descriptions || [];
                            if (formData.content) {
                                newManualContent.value = formData.content;
                            }
                            manualRegenerating.value = false;
                            showManualVersionSelect.value = true;
                            currentPrdDetailMessage.value = ensurePrdWorkflowMessage() || currentPrdDetailMessage.value;
                            showManualDetail.value = true;
                        }
                    } else {
                        currentStep.value = 4;
                        manualContent.value = formData.content;
                        imageMaskCount.value = formData.image_mask_count || 0;
                        imgDescriptions.value = formData.img_descriptions || [];
                        manualViewMode.value = 'preview';

                        const prdMsg = ensurePrdWorkflowMessage(aiMessageId);
                        if (prdMsg?.steps?.[0]) {
                            updatePrdWorkflowMessages((msg) => {
                                if (!msg.steps?.[0]) {
                                    return;
                                }
                                msg.steps[0].status = 'completed';
                                msg.steps[0].content = formData.content;
                                if (msg.steps[1]) msg.steps[1].status = 'pending';
                                if (msg.steps[2]) {
                                    msg.steps[2].status = 'pending';
                                    msg.steps[2].content = '';
                                }
                                if (msg.steps[3]) {
                                    msg.steps[3].status = 'pending';
                                    msg.steps[3].content = '';
                                }
                                msg.selectedStep = 0;
                            });
                            currentPrdDetailMessage.value = prdMsg;
                            showManualDetail.value = true;
                            showPrdDetail.value = false;
                            showCodePlanDetail.value = false;
                            showManualConfirm.value = false;
                        } else {
                            showManualConfirm.value = true;
                        }
                    }

                    isLoading.value = false;
                } else if (formData.type === 'PRD_COMPARE') {
                    prdRegenerating.value = false;
                    prdRegenerateComplete.value = true;
                    waitingForNewPrd.value = false;
                    originalPrd.value = formData.original_prd;
                    rewritePrd.value = formData.content;
                    showPrdCompare.value = true;
                    showPrdFeedback.value = true;
                    prdFeedback.value = '';
                    isLoading.value = false;
                } else if (formData.type === 'HTML_PREVIEW') {
                    htmlGenerating.value = false;
                    htmlRegenerating.value = false;
                    htmlGenerateComplete.value = true;
                    staticHtml.value = formData.content;
                    htmlFileId.value = formData.file_id || '';
                    showHtmlPreview.value = false;
                    showManualFeedback.value = false;
                    showImageUpload.value = true;

                    const prdMsg = ensurePrdWorkflowMessage(aiMessageId);
                    if (prdMsg?.steps?.[1]) {
                        updatePrdWorkflowMessages((msg) => {
                            if (!msg.steps?.[1]) {
                                return;
                            }
                            msg.steps[1].status = 'completed';
                            msg.steps[1].content = formData.content;
                            if (msg.steps[2]) {
                                msg.steps[2].status = 'in-progress';
                            }
                            msg.selectedStep = 1;
                        });
                        currentPrdDetailMessage.value = prdMsg;
                        showManualDetail.value = true;
                        showPrdDetail.value = false;
                        showCodePlanDetail.value = false;
                    }
                } else if (formData.type === 'IMAGE_UPLOAD') {
                    htmlGenerating.value = false;
                    htmlRegenerating.value = false;
                    manualRegenerating.value = false;
                    showImageUpload.value = true;
                    showHtmlPreview.value = false;

                    const prdMsg = ensurePrdWorkflowMessage(aiMessageId);
                    if (prdMsg?.steps?.[2]) {
                        updatePrdWorkflowMessages((msg) => {
                            if (!msg.steps?.[2]) {
                                return;
                            }
                            msg.steps[2].status = 'in-progress';
                            msg.steps[2].content = '请为您上传说明书所需的系统截图';
                            msg.selectedStep = 2;
                        });
                        currentPrdDetailMessage.value = prdMsg;
                        showManualDetail.value = true;
                        showPrdDetail.value = false;
                        showCodePlanDetail.value = false;
                    }
                    isLoading.value = false;
                } else if (formData.type === 'MANUAL_FINAL') {
                    isLoading.value = false;
                    manualRegenerating.value = false;
                    showManualVersionSelect.value = false;
                    showImageUpload.value = false;
                    manualViewMode.value = 'preview';
                    manualContent.value = formData.content;

                    const prdMsg = ensurePrdWorkflowMessage(aiMessageId);
                    if (prdMsg?.steps?.[3]) {
                        updatePrdWorkflowMessages((msg) => {
                            if (!msg.steps?.[3]) {
                                return;
                            }
                            if (msg.steps[2]) {
                                msg.steps[2].status = 'completed';
                            }
                            msg.steps[3].content = formData.content;
                            msg.steps[3].status = 'completed';
                            msg.steps[3].file_url = formData.file_url;
                            msg.selectedStep = 3;
                        });
                        currentPrdDetailMessage.value = prdMsg;
                    }

                    showManualDetail.value = true;
                    showPrdDetail.value = false;
                    showCodePlanDetail.value = false;
                    showManualConfirm.value = false;
                } else if (formData.type === 'CODE_PLAN') {
                    const codeMsg = ensureCodeWorkflowMessage(aiMessageId, true);
                    codePlanData.value = formData.content;
                    selectedCodePlanTab.value = 0;
                    showCodePlanDetail.value = true;
                    showManualDetail.value = false;
                    showPrdDetail.value = false;

                    if (codeMsg) {
                        codeMsg.codePlanData = formData.content;
                        codeMsg.selectedStep = 0;
                        codeMsg.steps = [
                            { name: '生成项目框架', status: 'completed', icon: 'fa-folder-tree', content: '' },
                            { name: '生成核心源码', status: 'pending', icon: 'fa-code', content: '' },
                            { name: '代码手册整理', status: 'pending', icon: 'fa-book-open', content: '' },
                            { name: '生成完整手册', status: 'pending', icon: 'fa-file-alt', content: '' }
                        ];
                    }
                } else if (formData.type === 'CODE_GEN_PLAN') {
                    codeGenPlanData.value = formData.content;
                    if (formData.content?.files_status) {
                        codeGenFileStatus.value = formData.content.files_status;
                    }
                } else if (formData.type === 'CODE_MANUAL') {
                    const codeMsg = ensureCodeWorkflowMessage(aiMessageId, true);
                    if (codeMsg?.steps?.[3]) {
                        codeMsg.steps[2].status = 'completed';
                        codeMsg.steps[3].status = 'completed';
                        codeMsg.steps[3].content = formData.content?.readme_content || '项目说明文档已整理完成';
                        if (formData.file_url) {
                            codeMsg.steps[3].file_url = formData.file_url;
                        }
                        codeMsg.selectedStep = 3;
                    }

                    codeManualResult.value = formData.content;
                    if (!archiveResult.value) {
                        archiveResult.value = {};
                    }
                    archiveResult.value.code_manual_url = formData.content?.file_url || formData.file_url || getSessionMaterialUrl('code_manual.md');
                    archiveResult.value.code_manual_content = formData.content?.manual_final || formData.content?.readme_content;
                    htmlPhaseLabelLive.value = '';
                    showCodePlanDetail.value = true;
                    showManualDetail.value = false;
                    showPrdDetail.value = false;
                    isLoading.value = false;
                } else if (formData.type === 'ARCHIVE_DONE') {
                    archiveResult.value = formData.content;
                    if (!archiveResult.value.code_manual_url) {
                        archiveResult.value.code_manual_url = getSessionMaterialUrl('code_manual.md');
                    }
                    codeManualResult.value = { manual_final: formData.content.code_manual_content, total_lines: '3000+' };
                    const codeMsg = ensureCodeWorkflowMessage(aiMessageId, true);
                    if (codeMsg?.steps?.[3]) {
                        codeMsg.steps[3].status = 'completed';
                        codeMsg.selectedStep = 3;
                    }
                    isLoading.value = false;
                } else if (formData.type === 'FORM_DATA') {
                    applicationFormData.value = formData.content;
                    if (!archiveResult.value) {
                        archiveResult.value = {};
                    }
                    archiveResult.value.application_form_url = formData.file_url;

                    const formMsg = ensureApplicationFormMessage();
                    if (formMsg?.steps?.[1]) {
                        formMsg.steps[0].status = 'completed';
                        formMsg.steps[1].status = 'completed';
                        formMsg.selectedStep = 1;
                        formMsg.content = '软著申请的全部材料已经生成完成，请按需下载。';
                        formMsg.formData = formData.content;
                        formMsg.fileUrl = formData.file_url;
                    }
                    isLoading.value = false;
                }
            } else if (data.event_type === 'MSG_FINAL') {
                isLoading.value = false;
                if (manualRegenerating.value && newManualContent.value) {
                    manualRegenerating.value = false;
                    showManualVersionSelect.value = true;
                    showManualDetail.value = true;
                }

                const currentMsg = getMessageById(aiMessageId);
                if (currentMsg) {
                    currentMsg.isStreaming = false;
                    currentMsg.displayContent = parseMarkdown(currentMsg.content);
                }
            } else if (data.event === 'error') {
                isLoading.value = false;
                manualRegenerating.value = false;
                addMessage('assistant', `抱歉，恢复任务时遇到了错误：${data.data?.message || '未知错误'}`);
            }
        };

        const resetChat = async () => {
            if (confirm('确定要重置对话吗？所有未保存的内容将丢失。')) {
                const previousSessionId = sessionId.value;
                await persistSessionSnapshot({ force: true });
                await fetchWithSession('/api/reset', { method: 'POST' }, { session_id: previousSessionId });

                applySessionSnapshot(buildDefaultSnapshot(createSessionId()));
                await refreshHistoryRecords();
            }
        };

        const submitManual = async (action = 'ACCEPT') => {
            if (action === 'EDIT' && !manualContent.value.trim()) {
                addMessage('assistant', '请输入修改意见或修正后的内容');
                return;
            }

            showManualConfirm.value = false;
            isManualSubmitting.value = true;

            const confirmedContent = manualContent.value;

            try {
                const response = await fetchWithSession('/api/prd/feedback', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({
                        action: action === 'ACCEPT' ? 'APPROVE' : 'REJECT',
                        content: confirmedContent
                    })
                });

                if (!response.body) {
                    throw new Error('Response body is null');
                }

                if (response.ok) {
                    if (action === 'ACCEPT') {
                        currentStep.value = 5; // 进入最终阶段
                        addMessage('assistant', '手册内容已确认，正在进行最后的项目完善...');
                    } else {
                        addMessage('assistant', '已提交修改意见，正在为您重新生成手册...');
                    }

                    const reader = response.body.getReader();
                    const decoder = new TextDecoder('utf-8');
                    let buffer = '';

                    while (true) {
                        const { done, value } = await reader.read();
                        if (value) {
                            buffer += decoder.decode(value, { stream: true });
                        }

                        const sseMessages = buffer.split('\n\n');
                        buffer = sseMessages.pop();

                        for (const msg of sseMessages) {
                            if (!msg.startsWith('data:')) continue;
                            const dataStr = msg.slice(5).trim();
                            if (!dataStr) continue;

                            try {
                                const data = JSON.parse(dataStr);
                                handleStreamEvent(data, action);
                            } catch (e) {
                                console.error('Error parsing stream data in submitManual:', e);
                            }
                        }

                        if (done) break;
                    }
                } else {
                    throw new Error('提交失败');
                }
            } catch (error) {
                addMessage('assistant', `提交失败: ${error.message}`);
            } finally {
                isManualSubmitting.value = false;
            }
        };

        const cancelManualConfirm = () => {
            showManualConfirm.value = false;
        };

        const saveSession = async () => {
            await persistSessionSnapshot({ force: true, notify: true });
        };

        const downloadMaterials = async () => {
            try {
                const response = await fetchWithSession('/api/download/materials', {
                    method: 'GET',
                    headers: {
                        'Content-Type': 'application/json'
                    }
                });

                if (response.ok) {
                    const blob = await response.blob();
                    const url = window.URL.createObjectURL(blob);
                    const a = document.createElement('a');
                    a.href = url;
                    a.download = 'software-copyright-materials.zip';
                    document.body.appendChild(a);
                    a.click();
                    document.body.removeChild(a);
                    window.URL.revokeObjectURL(url);
                } else {
                    throw new Error('下载失败');
                }
            } catch (error) {
                addMessage('assistant', `下载失败: ${error.message}`);
            }
        };

        const loadHistory = async (item) => {
            if (!item || !item.sessionId) {
                return;
            }

            try {
                await persistSessionSnapshot({ force: true });
                const response = await fetch(`/api/session/${encodeURIComponent(item.sessionId)}`);
                if (!response.ok) {
                    throw new Error('加载历史会话失败');
                }

                const data = await response.json();
                applySessionSnapshot({
                    ...(data.snapshot || {}),
                    sessionId: data.session_id || item.sessionId
                });
                await refreshHistoryRecords();
                await fetchResumeStatus(sessionId.value);
            } catch (error) {
                addMessage('assistant', `加载历史记录失败: ${error.message}`);
            }
        };

        const renameHistoryRecord = async (item) => {
            if (!item?.sessionId) {
                return;
            }

            const nextTitle = window.prompt('请输入新的软著名称', item.title || '');
            if (nextTitle === null) {
                return;
            }

            const trimmedTitle = nextTitle.trim();
            if (!trimmedTitle) {
                addMessage('assistant', '历史记录名称不能为空。');
                return;
            }

            try {
                const response = await fetch(`/api/session/${encodeURIComponent(item.sessionId)}/title`, {
                    method: 'PATCH',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({
                        title: trimmedTitle
                    })
                });

                if (!response.ok) {
                    throw new Error('重命名失败');
                }

                await refreshHistoryRecords();
            } catch (error) {
                addMessage('assistant', `重命名失败: ${error.message}`);
            }
        };

        const deleteHistoryRecord = async (item) => {
            if (!item?.sessionId) {
                return;
            }

            const title = item.title || '该历史记录';
            if (!window.confirm(`确定删除“${title}”吗？删除后历史、续跑状态和该会话材料都会一起清理。`)) {
                return;
            }

            try {
                const response = await fetch(`/api/session/${encodeURIComponent(item.sessionId)}`, {
                    method: 'DELETE'
                });

                if (!response.ok) {
                    throw new Error('删除失败');
                }

                removeStoredSnapshot(item.sessionId);
                await refreshHistoryRecords();

                if (item.sessionId === sessionId.value) {
                    applySessionSnapshot(buildDefaultSnapshot(createSessionId()));
                    await fetchResumeStatus(sessionId.value);
                }
            } catch (error) {
                addMessage('assistant', `删除失败: ${error.message}`);
            }
        };

        const submitRequirement = async () => {
            if (!editRequirement.value.trim()) {
                addMessage('assistant', '请输入完整的软件需求');
                return;
            }

            // 标记需求已确认
            requirementConfirmed.value = true;

            // 立即关闭需求确认窗口
            showRequirementConfirm.value = false;

            // 保存确认的需求内容 - 优先使用用户编辑后的内容
            const confirmedRequirement = editRequirement.value;

            // 创建"需求已确认"的气泡，可以点击查看
            const aiMessageId = messageId.value++;
            const aiMessage = {
                id: aiMessageId,
                role: 'assistant',
                content: confirmedRequirement,
                displayContent: '',
                isStreaming: false,
                toolName: 'requirement_confirmed',
                originalToolName: 'requirement_confirmed',
                confirmedRequirement: confirmedRequirement
            };
            messages.value.push(aiMessage);

            // 显示加载状态和PRD审核气泡
            isLoading.value = true;
            currentStep.value = 2; // 更新到PRD生成步骤
            prdContent.value = ''; // 清空PRD内容
            showPrdFeedback.value = true; // 直接显示PRD审核气泡
            scrollToBottom();

            try {
                // 调用API提交修改后的需求 - 返回流式响应
                const response = await fetchWithSession('/api/requirement/confirm', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({
                        requirement: confirmedRequirement,
                        action: confirmedRequirement !== originalRequirement.value ? 'EDIT' : 'ACCEPT'
                    })
                });

                // 检查响应是否支持流式
                if (!response.body) {
                    throw new Error('Response body is null');
                }

                const reader = response.body.getReader();
                const decoder = new TextDecoder('utf-8');
                let buffer = '';
                let prdReceived = false;
                let streamingComplete = false;

                // 读取流式响应
                while (true) {
                    const { done, value } = await reader.read();

                    if (value) {
                        buffer += decoder.decode(value, { stream: true });
                    }

                    // 处理SSE格式的消息
                    const sseMessages = buffer.split('\n\n');
                    buffer = sseMessages.pop();

                    for (const msg of sseMessages) {
                        if (!msg.startsWith('data:')) continue;

                        const dataStr = msg.slice(5).trim();
                        if (!dataStr) continue;

                        try {
                            const data = JSON.parse(dataStr);
                            console.log('Requirement confirm stream data:', data);

                            // 处理 PRD 内容流式输出 - 直接更新到prdContent变量
                            if (data.event === 'msg_chunk' && data.data && data.data.content) {
                                prdContent.value += data.data.content;
                                // 只有当用户接近底部时才自动滚动
                                const container = document.getElementById('chat-container');
                                if (container) {
                                    const isNearBottom = container.scrollHeight - container.scrollTop - container.clientHeight < 200;
                                    if (isNearBottom) {
                                        scrollToBottom();
                                    }
                                }
                            }
                            // 检查是否收到 PRD form_data (后端发送的是 msg_form 事件)
                            else if (data.event === 'msg_form' && data.data && data.data.type === 'PRD') {
                                prdContent.value = data.data.content;
                                prdReceived = true;
                            }
                            // 最终消息处理
                            else if (data.event_type === 'MSG_FINAL') {
                                isLoading.value = false;
                                streamingComplete = true;
                                prdGenerateComplete.value = true;
                            }
                        } catch (e) {
                            console.error('Error parsing stream data:', e);
                            console.error('Raw data string:', dataStr);
                        }
                    }

                    if (done) {
                        console.log('Stream done, checking remaining buffer:', buffer);
                        // 处理剩余的 buffer
                        if (buffer && buffer.startsWith('data:')) {
                            const dataStr = buffer.slice(5).trim();
                            if (dataStr) {
                                try {
                                    const data = JSON.parse(dataStr);
                                    console.log('Processing remaining buffer data:', data);

                                    if (data.event === 'msg_chunk' && data.data && data.data.content) {
                                        prdContent.value += data.data.content;
                                        scrollToBottom();
                                    } else if (data.event === 'msg_form' && data.data && data.data.type === 'PRD') {
                                        prdContent.value = data.data.content;
                                        prdReceived = true;
                                    } else if (data.event_type === 'MSG_FINAL') {
                                        isLoading.value = false;
                                        streamingComplete = true;
                                        prdGenerateComplete.value = true;
                                    }
                                } catch (e) {
                                    console.error('Error parsing remaining buffer:', e);
                                }
                            }
                        }
                        break;
                    }
                }

                // PRD反馈表单已经在前面显示了，这里只需标记接收完成
                isLoading.value = false;

            } catch (error) {
                addMessage('assistant', `提交需求失败: ${error.message}`);
            } finally {
                isLoading.value = false;
            }
        };

        const cancelRequirement = async () => {
            try {
                // 发送取消请求
                await fetchWithSession('/api/requirement/confirm', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({
                        requirement: '',
                        action: 'END'
                    })
                });

                // 重置状态
                requirementConfirmed.value = false;
                showRequirementConfirm.value = false;
                inputText.value = '';
                addMessage('assistant', '请重新输入您的软件需求：');
            } catch (error) {
                showRequirementConfirm.value = false;
                addMessage('assistant', `取消失败: ${error.message}`);
            }
        };

        const submitPrdFeedback = async (action) => {
            if (isPrdSubmitting.value) return;

            isPrdSubmitting.value = true;

            // 准备流式输出的消息ID
            let streamMessageId = null;
            let progressInterval = null;

            if (action === 'APPROVE') {
                showPrdFeedback.value = false;
                showPrdEdit.value = false;
                prdRegenerating.value = false;
                prdRegenerateComplete.value = false;
                prdFeedback.value = '';

                // 更新进度条到手册生成步骤
                currentStep.value = 3;

                // 先添加PRD内容为纯文本气泡
                const prdMessageId = messageId.value++;
                const prdMessage = {
                    id: prdMessageId,
                    role: 'assistant',
                    content: prdContent.value,
                    displayContent: parseMarkdown(prdContent.value),
                    isStreaming: false
                };
                messages.value.push(prdMessage);

                // 再创建包含子条目的用户手册气泡
                const aiMessageId = messageId.value++;
                const aiMessage = {
                    id: aiMessageId,
                    role: 'assistant',
                    content: '',
                    displayContent: '',
                    isStreaming: false,
                    toolName: 'prd_confirmed',
                    originalToolName: 'prd_confirmed',
                    selectedStep: 0,
                    steps: [
                        { name: '生成手册', status: 'in-progress', icon: 'fa-book-open', content: '' },
                        { name: '生成静态网页项目', status: 'pending', icon: 'fa-file-code', content: '' },
                        { name: '上传图片', status: 'pending', icon: 'fa-images', content: '' },
                        { name: '完整手册', status: 'pending', icon: 'fa-file-alt', content: '' }
                    ]
                };
                messages.value.push(aiMessage);
                currentPrdConfirmedMessage.value = aiMessage; // 保存当前消息引用

                // 立即打开用户手册弹窗
                currentPrdDetailMessage.value = aiMessage;
                showManualDetail.value = true;

                // 不显示临时气泡，直接在用户手册弹窗中显示内容
                streamMessageId = null;
            } else if (action === 'REJECT') {
                showPrdFeedback.value = false;
                showPrdEdit.value = false;
                prdRegenerating.value = true;
                prdRegenerateComplete.value = false;
                originalPrd.value = prdContent.value; // 保存现有PRD内容
                rewritePrd.value = ''; // 清空新PRD内容
                showPrdCompare.value = true; // 立即显示版本对比界面
                waitingForNewPrd.value = true; // 设置标志位，表明我们在等待新内容
                // 这里不要立即清空，否则 fetch 时发送的就是空内容
                streamMessageId = null; // 不需要显示加载消息，因为已经显示了版本对比界面
                scrollToBottom();
            }

            try {
                const response = await fetchWithSession('/api/prd/feedback', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({
                        action: action,
                        content: prdFeedback.value
                    })
                });

                // 检查响应是否支持流式
                if (!response.body) {
                    throw new Error('Response body is null');
                }

                if (action === 'APPROVE') {
                    if (streamMessageId) {
                        const streamMessageIndex = messages.value.findIndex(m => m.id === streamMessageId);
                        if (streamMessageIndex !== -1) {
                            messages.value[streamMessageIndex].isStreaming = true;
                        }
                    }
                    scrollToBottom();
                }

                const reader = response.body.getReader();
                const decoder = new TextDecoder('utf-8');
                let buffer = '';
                let formDataReceived = null;

                // 读取流式响应
                while (true) {
                    const { done, value } = await reader.read();

                    if (value) {
                        buffer += decoder.decode(value, { stream: true });
                    }

                    // 处理SSE格式的消息
                    const sseMessages = buffer.split('\n\n');
                    buffer = sseMessages.pop();

                    for (const msg of sseMessages) {
                        if (!msg.startsWith('data:')) continue;

                        const dataStr = msg.slice(5).trim();
                        if (!dataStr) continue;

                        try {
                            const data = JSON.parse(dataStr);
                            console.log('PRD feedback stream data:', data);

                            // 处理流式内容输出
                            if (data.event === 'msg_chunk' && data.data && data.data.content) {
                                if (action === 'APPROVE' && currentPrdConfirmedMessage.value) {
                                    // 把流式内容加到 prd_confirmed 气泡的当前步骤中
                                    const currentStepIndex = currentPrdConfirmedMessage.value.steps.findIndex(s => s.status === 'in-progress');
                                    if (currentStepIndex !== -1) {
                                        // 使用Vue的响应式更新方式
                                        const newContent = currentPrdConfirmedMessage.value.steps[currentStepIndex].content + data.data.content;
                                        currentPrdConfirmedMessage.value.steps[currentStepIndex].content = newContent;
                                        // 确保currentPrdDetailMessage也更新
                                        if (currentPrdDetailMessage.value && currentPrdDetailMessage.value.id === currentPrdConfirmedMessage.value.id) {
                                            currentPrdDetailMessage.value.steps[currentStepIndex].content = newContent;
                                        }
                                    }
                                    // 只有当用户接近底部时才自动滚动
                                    scrollToBottom('prd-scroll-container');
                                } else if (action === 'REJECT') {
                                    // 当用户拒绝PRD时，流式更新右侧的新PRD内容
                                    rewritePrd.value += data.data.content;
                                    scrollToBottom('prd-rewrite-scroll');
                                }
                            }
                            // 检查是否收到 form_data
                            if (data.event === 'msg_form' && data.data) {
                                console.log('收到 msg_form 事件:', data.data.type, '当前 action:', action, 'prdRegenerating:', prdRegenerating.value, 'waitingForNewPrd:', waitingForNewPrd.value, 'prdContent长度:', prdContent.value.length);
                                formDataReceived = data.data;

                                if (action === 'REJECT' && data.data.type === 'MANUAL') {
                                    console.log('当前 action 为 REJECT，忽略 MANUAL 类型的 msg_form 事件');
                                    continue;
                                }

                                // 根据 action 类型来处理不同的 msg_form 事件
                                if (action === 'REJECT' && data.data.type === 'PRD_COMPARE') {
                                    if (!waitingForNewPrd.value) {
                                        console.log('waitingForNewPrd 为 false，忽略 msg_form 事件');
                                        continue;
                                    }
                                    waitingForNewPrd.value = false; // 重置标志位，我们已经收到了新内容
                                    prdRegenerating.value = false;
                                    prdRegenerateComplete.value = true;
                                    prdGenerateComplete.value = true;
                                    // 已经在流式更新时设置了rewritePrd.value，不需要再从data.data.content获取
                                    showPrdFeedback.value = true;
                                    prdFeedback.value = '';
                                } else if (action !== 'APPROVE' && action !== 'REJECT' && data.data.type === 'PRD') {
                                    prdRegenerating.value = false;
                                    prdRegenerateComplete.value = false;
                                    prdGenerateComplete.value = true;
                                    prdContent.value = data.data.content;
                                    prdMessageId.value = streamMessageId; // 设置PRD消息ID
                                    showPrdFeedback.value = true;
                                    prdFeedback.value = '';
                                } else if (action === 'APPROVE' && data.data.type === 'MANUAL') {
                                    manualRegenerating.value = false;
                                    htmlRegenerating.value = false;
                                    prdRegenerating.value = false;
                                    prdRegenerateComplete.value = false;
                                    showPrdFeedback.value = false;
                                    currentStep.value = 4;
                                    prdFeedback.value = '';

                                    // 设置用户手册内容（不显示左侧审核气泡，只在右侧显示）
                                    manualContent.value = data.data.content;
                                    imageMaskCount.value = data.data.image_mask_count || 0;
                                    imgDescriptions.value = data.data.img_descriptions || [];
                                    showManualFeedback.value = false;
                                    showManualDetail.value = true;

                                    // 删除临时的流消息
                                    if (streamMessageId !== null) {
                                        const finalMsgIndex = messages.value.findIndex(m => m.id === streamMessageId);
                                        if (finalMsgIndex !== -1) {
                                            messages.value.splice(finalMsgIndex, 1);
                                        }
                                    }

                                    // 更新 prd_confirmed 气泡的步骤状态 - 保持步骤1为完成，不立即跳转到步骤2
                                    if (currentPrdConfirmedMessage.value) {
                                        currentPrdConfirmedMessage.value.steps[0].status = 'completed';
                                        currentPrdConfirmedMessage.value.steps[0].content = data.data.content;
                                        currentPrdConfirmedMessage.value.steps[1].status = 'pending';
                                        currentPrdConfirmedMessage.value.steps[2].status = 'pending';
                                        currentPrdConfirmedMessage.value.steps[2].content = '';
                                        currentPrdConfirmedMessage.value.steps[3].status = 'pending';
                                        currentPrdConfirmedMessage.value.steps[3].content = '';
                                        currentPrdConfirmedMessage.value.selectedStep = 0;
                                        // 同步更新到currentPrdDetailMessage
                                        if (currentPrdDetailMessage.value && currentPrdDetailMessage.value.id === currentPrdConfirmedMessage.value.id) {
                                            currentPrdDetailMessage.value.steps[0].status = 'completed';
                                            currentPrdDetailMessage.value.steps[0].content = data.data.content;
                                            currentPrdDetailMessage.value.steps[1].status = 'pending';
                                            currentPrdDetailMessage.value.steps[2].status = 'pending';
                                            currentPrdDetailMessage.value.steps[2].content = '';
                                            currentPrdDetailMessage.value.steps[3].status = 'pending';
                                            currentPrdDetailMessage.value.steps[3].content = '';
                                            currentPrdDetailMessage.value.selectedStep = 0;
                                        }
                                    }
                                } else if (action === 'APPROVE' && data.data.type === 'HTML_PREVIEW') {
                                    if (progressInterval) {
                                        clearInterval(progressInterval);
                                        progressInterval = null;
                                    }
                                    htmlGenerating.value = false;
                                    htmlGeneratingProgress.value = 100;
                                    htmlGenerateComplete.value = true;
                                    htmlRegenerating.value = false;
                                    staticHtml.value = data.data.content;
                                    htmlFileId.value = data.data.file_id || '';

                                    // 更新 prd_confirmed 气泡的步骤状态
                                    if (currentPrdConfirmedMessage.value) {
                                        currentPrdConfirmedMessage.value.steps[1].status = 'completed';
                                        currentPrdConfirmedMessage.value.steps[1].content = data.data.content;
                                        currentPrdConfirmedMessage.value.steps[2].status = 'in-progress';
                                        currentPrdConfirmedMessage.value.selectedStep = 2;
                                        // 同步更新到currentPrdDetailMessage
                                        if (currentPrdDetailMessage.value && currentPrdDetailMessage.value.id === currentPrdConfirmedMessage.value.id) {
                                            currentPrdDetailMessage.value.steps[1].status = 'completed';
                                            currentPrdDetailMessage.value.steps[1].content = data.data.content;
                                            currentPrdDetailMessage.value.steps[2].status = 'in-progress';
                                            currentPrdDetailMessage.value.selectedStep = 2;
                                        }
                                    }

                                    showHtmlPreview.value = false;
                                    showManualFeedback.value = false;
                                    showImageUpload.value = true;
                                } else if (action === 'APPROVE' && data.data.type === 'IMAGE_UPLOAD') {
                                    htmlRegenerating.value = false;
                                    manualRegenerating.value = false;

                                    // 更新 prd_confirmed 气泡的步骤状态
                                    if (currentPrdConfirmedMessage.value) {
                                        currentPrdConfirmedMessage.value.steps[2].content = '请为您上传说明书所需的系统截图';
                                        currentPrdConfirmedMessage.value.selectedStep = 2;
                                        // 同步更新到currentPrdDetailMessage
                                        if (currentPrdDetailMessage.value && currentPrdDetailMessage.value.id === currentPrdConfirmedMessage.value.id) {
                                            currentPrdDetailMessage.value.steps[2].content = '请为您上传说明书所需的系统截图';
                                            currentPrdDetailMessage.value.selectedStep = 2;
                                        }
                                    }
                                }
                                else if (action === 'APPROVE' && data.data.type === 'Plan') {
                                    currentStep.value = 3;
                                }
                            }
                            // 最终消息处理
                            else if (data.event_type === 'MSG_FINAL') {
                                // 临时消息已在收到 msg_form 时删除，这里不需要处理
                            }
                        } catch (e) {
                            console.error('Error parsing stream data:', e);
                            console.error('Raw data string:', dataStr);
                        }
                    }

                    if (done) {
                        console.log('Stream done, checking remaining buffer:', buffer);
                        // 处理剩余的 buffer
                        if (buffer && buffer.startsWith('data:')) {
                            const dataStr = buffer.slice(5).trim();
                            if (dataStr) {
                                try {
                                    const data = JSON.parse(dataStr);
                                    console.log('Processing remaining buffer data:', data);
                                } catch (e) {
                                    console.error('Error parsing remaining buffer:', e);
                                }
                            }
                        }
                        break;
                    }
                }

            } catch (error) {
                prdRegenerating.value = false;
                prdRegenerateComplete.value = false;
                addMessage('assistant', `提交反馈失败: ${error.message}`);
            } finally {
                isPrdSubmitting.value = false;
            }
        };

        const selectPrdVersion = async (version) => {
            if (isPrdSubmitting.value) return;

            isPrdSubmitting.value = true;
            isLoading.value = true;

            try {
                showPrdCompare.value = false;
                prdRegenerateComplete.value = false;

                const action = version === 'original' ? 'SELECT_ORIGINAL' : 'SELECT_REWRITE';

                const response = await fetchWithSession('/api/prd/feedback', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({
                        action: action
                    })
                });

                // 检查响应是否支持流式
                if (!response.body) {
                    throw new Error('Response body is null');
                }

                // 使用一个临时的 streamMessageId（不显示在界面上）
                const streamMessageId = 'temp-' + Date.now();

                const reader = response.body.getReader();
                const decoder = new TextDecoder('utf-8');
                let buffer = '';

                // 读取流式响应
                while (true) {
                    const { done, value } = await reader.read();

                    if (value) {
                        buffer += decoder.decode(value, { stream: true });
                    }

                    // 处理SSE格式的消息
                    const sseMessages = buffer.split('\n\n');
                    buffer = sseMessages.pop();

                    for (const msg of sseMessages) {
                        if (!msg.startsWith('data:')) continue;

                        const dataStr = msg.slice(5).trim();
                        if (!dataStr) continue;

                        try {
                            const data = JSON.parse(dataStr);
                            console.log('Select PRD version stream data:', data);

                            // 处理流式内容输出 - 选择版本时只更新PRD内容
                            if (data.event === 'msg_chunk' && data.data && data.data.content) {
                                prdContent.value += data.data.content;
                                scrollToBottom();
                            }
                            // 检查是否收到 form_data
                            else if (data.event === 'msg_form' && data.data) {
                                if (data.data.type === 'PRD') {
                                    prdContent.value = data.data.content;
                                    showPrdFeedback.value = true;
                                }
                            }
                            // 最终消息处理
                            else if (data.event_type === 'MSG_FINAL') {
                                isLoading.value = false;
                            }
                        } catch (e) {
                            console.error('Error parsing stream data:', e);
                            console.error('Raw data string:', dataStr);
                        }
                    }

                    if (done) {
                        console.log('Stream done, checking remaining buffer:', buffer);
                        break;
                    }
                }

            } catch (error) {
                addMessage('assistant', `选择版本失败: ${error.message}`);
            } finally {
                isPrdSubmitting.value = false;
                isLoading.value = false;
            }
        };

        // 用户手册直接编辑相关函数
        const startManualFeedbackEdit = () => {
            manualViewMode.value = 'edit';
            showManualConfirm.value = true;
        };

        const startManualDirectEdit = () => {
            // 同步 content 到 sidebar 显示用的 ref (如果需要)
            manualViewMode.value = 'edit';
            showManualConfirm.value = true;
        };

        const cancelManualEdit = () => {
            manualViewMode.value = 'preview';
            showManualConfirm.value = false;
            showManualEdit.value = false;
            manualEditMode.value = '';
        };

        // 版本选择相关函数
        const selectManualVersion = (version) => {
            selectedManualVersion.value = version;
        };

        const confirmManualVersion = () => {
            if (selectedManualVersion.value === 'original') {
                // 恢复原始版本
                manualContent.value = manualContent.value;
                if (currentPrdConfirmedMessage.value && currentPrdConfirmedMessage.value.steps[0]) {
                    currentPrdConfirmedMessage.value.steps[0].content = manualContent.value;
                }
                if (currentPrdDetailMessage.value && currentPrdDetailMessage.value.steps[0]) {
                    currentPrdDetailMessage.value.steps[0].content = manualContent.value;
                }
            } else {
                // 使用新版本
                manualContent.value = newManualContent.value;
                if (currentPrdConfirmedMessage.value && currentPrdConfirmedMessage.value.steps[0]) {
                    currentPrdConfirmedMessage.value.steps[0].content = newManualContent.value;
                }
                if (currentPrdDetailMessage.value && currentPrdDetailMessage.value.steps[0]) {
                    currentPrdDetailMessage.value.steps[0].content = newManualContent.value;
                }
            }

            showManualVersionSelect.value = false;
            // 恢复窗口大小
            manualRegenerating.value = false;
        };

        const submitManualFeedback = async (action, extraContent = null) => {
            if (isManualSubmitting.value) return;

            isManualSubmitting.value = true;
            isLoading.value = true;

            let streamMessageId = null;
            let progressInterval = null;

            try {

                if (action === 'APPROVE') {
                    showManualFeedback.value = false;
                    showManualEdit.value = false;
                    manualEditMode.value = '';

                    // 仅在步骤0 (确认手册正文) 时启动 HTML 原型生成逻辑
                    if (currentPrdDetailMessage.value && currentPrdDetailMessage.value.selectedStep === 0) {
                        // 更新用户手册弹窗 - 准备生成网页
                        if (currentPrdConfirmedMessage.value) {
                            currentPrdConfirmedMessage.value.steps[1].status = 'in-progress';
                            currentPrdConfirmedMessage.value.selectedStep = 1;
                            // 同步更新到currentPrdDetailMessage
                            if (currentPrdDetailMessage.value && currentPrdDetailMessage.value.id === currentPrdConfirmedMessage.value.id) {
                                currentPrdDetailMessage.value.steps[1].status = 'in-progress';
                                currentPrdDetailMessage.value.selectedStep = 1;
                            }
                        }

                        htmlGenerating.value = true;
                        htmlGeneratingProgress.value = 0;
                        htmlGenerateComplete.value = false;
                        staticHtml.value = ''; // 重置 HTML 内容，准备接收新流

                        // 重置 Plan-and-Solve 追踪器
                        htmlPlanData.value = null;
                        htmlStepsCompleted.value = 0;
                        htmlStepsCurrent.value = -1;
                        htmlPhaseLabelLive.value = '';
                        showPlanDetail.value = false;
                        showStepsDetail.value = true;

                        progressInterval = setInterval(() => {
                            // 规划阶段：最多走到 25% 就不动了，等后端推送事件
                            if (htmlGeneratingProgress.value < 25 && !htmlPlanData.value) {
                                const increment = Math.random() * 3 + 1;
                                htmlGeneratingProgress.value = Math.min(25, Math.floor(htmlGeneratingProgress.value + increment));
                            }
                        }, 500);
                    }
                    // 步骤3 (确认最终手册)
                    else if (currentPrdDetailMessage.value && currentPrdDetailMessage.value.selectedStep === 3 && !extraContent) {
                        currentStep.value = 4; // 进入代码文档生成阶段
                        showManualDetail.value = false; // 关闭手册面板
                        showPrdDetail.value = false; // 同时彻底关闭PRD面板，防止布局残留
                        htmlPhaseLabelLive.value = ''; // 极其重要：清理上一阶段（如区块[4/4]）的状态残留
                        codeExtractionFrontendProgress.value = 0;
                        codeExtractionBackendProgress.value = 0;
                        codeExtractionMergeProgress.value = 0;
                        codeGenProgress.value = 0; // 确保总进度条从 0 开始
                        
                        // 创建“代码手册”进度气泡
                        const codeMsg = {
                            id: messageId.value++,
                            role: 'assistant',
                            content: '手册内容已确认，正在为您生成全套源代码...',
                            isStreaming: false,
                            toolName: '代码文档生成',
                            originalToolName: 'code_generation_started',
                             steps: [
                                 { name: '生成项目框架', status: 'in-progress', icon: 'fa-folder-tree', content: '' },
                                 { name: '生成核心源码', status: 'pending', icon: 'fa-code', content: '' },
                                 { name: '代码手册整理', status: 'pending', icon: 'fa-book', content: '' },
                                 { name: '生成完整手册', status: 'pending', icon: 'fa-file-alt', content: '' }
                             ],
                            selectedStep: 0
                        };
                        messages.value.push(codeMsg);
                        currentCodeGeneratingMessage.value = codeMsg;
                        streamMessageId = codeMsg.id; // 设置当前流的消息 ID，以便后续填充数据
                        showCodePlanDetail.value = true;
                        showManualDetail.value = false;
                        showPrdDetail.value = false;
                    }
                } else if (action === 'REJECT') {
                    showManualFeedback.value = false;
                    showManualEdit.value = false;
                    manualEditMode.value = '';
                    showManualConfirm.value = false; // Add this line to hide the modal
                    console.log('--- REJECT ACTION: 初始化状态并准备接收流 ---');
                    manualRegenerating.value = true;
                    showManualVersionSelect.value = false;
                    newManualContent.value = '';
                    waitingForNewManual.value = true;

                    // 备份当前内容到 manualContent 和 originalImgDescriptions 用于对比
                    if (currentPrdConfirmedMessage.value && currentPrdConfirmedMessage.value.steps && currentPrdConfirmedMessage.value.steps[0]) {
                        manualContent.value = String(currentPrdConfirmedMessage.value.steps[0].content);
                        originalImgDescriptions.value = [...imgDescriptions.value];
                        console.log('原始版本与图片描述已备份，长度:', manualContent.value.length);
                    }

                    // 专门清空暂存变量，左侧新版本UI将不再展示任何说明直到最后生成完成
                    newImgDescriptions.value = [];
                    imageMaskCount.value = 0;

                    currentPrdDetailMessage.value = currentPrdConfirmedMessage.value;
                    showManualDetail.value = true;

                    // 不再生成额外的气泡，所有交互都在右侧面板进行
                    streamMessageId = null;
                    isLoading.value = true;
                }
                scrollToBottom();

                // 根据不同模式传递不同的内容
                let submitContent = extraContent || manualFeedback.value;
                if (!extraContent) {
                    if (action === 'APPROVE' && manualEditMode.value === 'direct') {
                        // 直接编辑模式下，传递编辑后的内容
                        submitContent = manualContent.value;
                    } else if (action === 'REJECT') {
                        // 确保修改意见模式下传递修改意见
                        submitContent = manualFeedback.value;
                    }
                }

                const response = await fetchWithSession('/api/prd/feedback', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({
                        action: action,
                        content: submitContent
                    })
                });

                if (!response.body) {
                    throw new Error('Response body is null');
                }

                const reader = response.body.getReader();
                const decoder = new TextDecoder('utf-8');
                let buffer = '';
                let formDataReceived = null;

                while (true) {
                    const { done, value } = await reader.read();

                    if (value) {
                        buffer += decoder.decode(value, { stream: true });
                    }

                    const sseMessages = buffer.split('\n\n');
                    buffer = sseMessages.pop();

                    for (const msg of sseMessages) {
                        if (!msg.startsWith('data:')) continue;

                        const dataStr = msg.slice(5).trim();
                        if (!dataStr) continue;

                        try {
                            const data = JSON.parse(dataStr);
                            console.log('Manual feedback stream data:', data);

                            if (data.event === 'msg_chunk' && data.data && data.data.content) {
                                if (streamMessageId !== null) {
                                    const msgIndex = messages.value.findIndex(m => m.id === streamMessageId);
                                    if (msgIndex !== -1) {
                                        const currentMsg = messages.value[msgIndex];
                                        // 如果正在重新生成手册，不要把手册正文流进聊天气泡，保持气泡为提示语
                                        if (manualRegenerating.value) {
                                            // 保持静态提示语，不累加 content
                                            if (!currentMsg.content.includes('已在右侧板块')) {
                                                currentMsg.content = '已在右侧板块为您重新生成使用说明书，请稍候...';
                                                currentMsg.displayContent = currentMsg.content;
                                            }
                                        } else {
                                            currentMsg.content += data.data.content;
                                            currentMsg.displayContent = parseMarkdown(currentMsg.content);
                                        }
                                        scrollToBottom('chat-container');
                                    }
                                }
                                // 实时更新 newManualContent，用于右侧分屏显示新版本
                                if (manualRegenerating.value) {
                                    newManualContent.value += data.data.content;
                                    scrollToBottom('manual-new-scroll');
                                }
                                // 对于APPROVE操作，不处理流式消息，只在msg_form时处理
                            }

                            // 实时图像描述推送事件（流式生成中遇到 </images> 时立即触发）
                            if (data.event === 'imgs_parsed' && data.data && data.data.img_descriptions) {
                                console.log('收到 imgs_parsed 实时事件:', data.data.img_descriptions.length, '条');
                                if (manualRegenerating.value) {
                                    // 正在重新生成时，立刻更新新版本的图像描述
                                    newImgDescriptions.value = data.data.img_descriptions;
                                } else {
                                    // 首次生成时，直接更新当前图像描述
                                    imgDescriptions.value = data.data.img_descriptions;
                                    imageMaskCount.value = data.data.img_descriptions.length;
                                }
                            }

                            if (data.event === 'html_stream_chunk' && data.data) {
                                const chunkData = data.data;
                                const phase = chunkData.phase || '';
                                const phaseLabel = chunkData.phase_label || '';

                                // 强制重置逻辑：如果收到 starting 信号，立刻清空所有进度条
                                if (phase === 'starting') {
                                    codeExtractionFrontendProgress.value = 0;
                                    codeExtractionBackendProgress.value = 0;
                                    codeExtractionMergeProgress.value = 0;
                                    codeGenProgress.value = 0;
                                }

                                // 进度与状态标签路由
                                // 只要处于代码生成阶段 (currentStep === 4)，就更新相关进度条
                                if (currentStep.value === 4 || (currentCodeGeneratingMessage.value && currentCodeGeneratingMessage.value.selectedStep >= 1)) {
                                    if (chunkData.progress !== undefined) codeGenProgress.value = chunkData.progress;
                                    if (chunkData.frontend_progress !== undefined) codeExtractionFrontendProgress.value = chunkData.frontend_progress;
                                    if (chunkData.backend_progress !== undefined) codeExtractionBackendProgress.value = chunkData.backend_progress;
                                    if (chunkData.merge_progress !== undefined) codeExtractionMergeProgress.value = chunkData.merge_progress;
                                    if (phaseLabel) codeGenPhaseLabel.value = phaseLabel;
                                } else {
                                    if (chunkData.progress !== undefined) htmlGeneratingProgress.value = chunkData.progress;
                                    if (phaseLabel) htmlPhaseLabelLive.value = phaseLabel;
                                }

                                // 状态机逻辑处理 (Phase transitions)
                                if (phase === 'planning_done') {
                                    htmlGeneratingProgress.value = 50;
                                }
                                
                                if (phase === 'framework_done' || phase === 'generation_started') {
                                    if (currentCodeGeneratingMessage.value) {
                                        currentCodeGeneratingMessage.value.steps[0].status = 'completed';
                                        currentCodeGeneratingMessage.value.steps[1].status = 'in-progress';
                                        currentCodeGeneratingMessage.value.selectedStep = 1;
                                    }
                                    if (chunkData.progress === undefined) htmlGeneratingProgress.value = 50;
                                }

                                if (phase === 'generation_done') {
                                    if (currentCodeGeneratingMessage.value) {
                                        currentCodeGeneratingMessage.value.steps[1].status = 'completed';
                                        currentCodeGeneratingMessage.value.steps[2].status = 'in-progress';
                                        currentCodeGeneratingMessage.value.selectedStep = 2;
                                    }
                                }

                                 if (phase === 'extracting') {
                                     if (currentCodeGeneratingMessage.value && currentCodeGeneratingMessage.value.selectedStep < 2) {
                                         currentCodeGeneratingMessage.value.steps[1].status = 'completed';
                                         currentCodeGeneratingMessage.value.steps[2].status = 'in-progress';
                                         currentCodeGeneratingMessage.value.selectedStep = 2;
                                     }
                                 }
                                
                                if (phase === 'refining_done') {
                                    if (currentCodeGeneratingMessage.value) {
                                        currentCodeGeneratingMessage.value.steps[2].status = 'completed';
                                        currentCodeGeneratingMessage.value.steps[3].status = 'in-progress';
                                        currentCodeGeneratingMessage.value.selectedStep = 3;
                                    }
                                }

                                if (phase === 'manual_done') {
                                    codeGenProgress.value = 100;
                                    codeExtractionFrontendProgress.value = 100;
                                    codeExtractionBackendProgress.value = 100;
                                    codeExtractionMergeProgress.value = 100;
                                    if (currentCodeGeneratingMessage.value) {
                                        currentCodeGeneratingMessage.value.steps[2].status = 'completed';
                                        currentCodeGeneratingMessage.value.steps[3].status = 'completed';
                                        currentCodeGeneratingMessage.value.selectedStep = 3;
                                    }
                                }

                                // 处理申请表生成开始事件
                                if (phase === 'form_generation_started') {
                                    // 创建申请表气泡
                                    const newMsgId = addMessage('assistant', '正在为您智能合成软著申报申请表...');
                                    const newMsg = messages.value.find(m => m.id === newMsgId);
                                    if (newMsg) {
                                        newMsg.selectedStep = 0;
                                        newMsg.steps = [
                                            { name: '生成申请表信息', status: 'in-progress', icon: 'fa-table', content: '' },
                                            { name: '完整申请表', status: 'pending', icon: 'fa-file-signature', content: '' }
                                        ];
                                        newMsg.toolName = '申请表生成';
                                        currentApplicationFormMessage.value = newMsg;
                                    }
                                }

                                // 处理申请表生成完成事件
                                if (phase === 'form_generation_done') {
                                    if (currentApplicationFormMessage.value) {
                                        const msg = currentApplicationFormMessage.value;
                                        if (msg.steps) {
                                            msg.steps[0].status = 'completed';
                                            msg.steps[1].status = 'in-progress';
                                            msg.selectedStep = 1;
                                        }
                                    }
                                }

                                // 处理申请表生成最终完成事件
                                if (phase === 'form_generation_final') {
                                    if (currentApplicationFormMessage.value) {
                                        const msg = currentApplicationFormMessage.value;
                                        if (msg.steps) {
                                            msg.steps[0].status = 'completed';
                                            msg.steps[1].status = 'completed';
                                            msg.selectedStep = 1;
                                            msg.content = '软著申请的全部材料已经生成完成，请按需下载。';
                                        }
                                    }
                                    
                                    // 创建任务完成提示气泡
                                    addMessage('assistant', '恭喜！软件著作权申请材料已经全部生成完成，包括：\n\n1. 软件需求规格说明书（PRD）\n2. 用户手册（带系统截图）\n3. 代码手册（核心代码提取）\n4. 软件著作权登记申请表\n\n您可以根据需要下载这些材料，用于软著申请。');
                                    
                                    // 重置流程状态，确保任务结束
                                    currentStep.value = 1;
                                    isLoading.value = false;
                                    isSubmitting.value = false;
                                    manualRegenerating.value = false;
                                    currentCodeGeneratingMessage.value = null;
                                    currentApplicationFormMessage.value = null;
                                }

                                // Plan-and-Solve: 模块进度追踪
                                if (phase === 'solving') {
                                    const match = phaseLabel.match(/\[(\d+)\/\d+\]/);
                                    if (match) {
                                        const currentIdx = parseInt(match[1]) - 1; 
                                        htmlStepsCurrent.value = currentIdx;
                                        if (htmlPlanData.value && htmlPlanData.value.steps) {
                                            const total = htmlPlanData.value.steps.length;
                                            const stepProgress = 50 / total;
                                            htmlGeneratingProgress.value = Math.floor(50 + (currentIdx * stepProgress) + (stepProgress / 2));
                                        }
                                    }
                                }

                                if (phase === 'step_done' && chunkData.step_index !== undefined) {
                                    const completedNum = chunkData.steps_completed || (htmlStepsCompleted.value + 1);
                                    htmlStepsCompleted.value = completedNum;
                                    htmlStepsCurrent.value = completedNum; // 移至下一项
                                    console.log(`Step ${chunkData.step_index} marked done. Total completed: ${completedNum}`);
                                }

                                // 累加生成的 HTML 内容
                                if (chunkData.content) {
                                    staticHtml.value += chunkData.content;
                                    scrollToBottom('detail-container');
                                    if (currentPrdConfirmedMessage.value) {
                                        currentPrdConfirmedMessage.value.steps[1].content = staticHtml.value;
                                        if (currentPrdDetailMessage.value && currentPrdDetailMessage.value.id === currentPrdConfirmedMessage.value.id) {
                                            currentPrdDetailMessage.value.steps[1].content = staticHtml.value;
                                        }
                                    }
                                }
                            }
                            
                            // 软著申请表流式内容处理
                            if (data.event === 'form_chunk' && data.data) {
                                applicationFormMd.value += data.data.content;
                                scrollToBottom('detail-container');
                            }

                            // 后端推送 plan JSON 数据（通过专属事件）
                            if (data.event === 'html_plan_ready' && data.data) {
                                htmlPlanData.value = data.data;
                                htmlStepsCompleted.value = 0;
                                htmlStepsCurrent.value = 0;
                                showPlanDetail.value = true;
                                console.log('收到 HTML Plan:', htmlPlanData.value.title, htmlPlanData.value.steps?.length, '步骤');
                            }


                            if (data.event === 'msg_form' && data.data) {
                                console.log('收到 msg_form 事件:', data.data.type, 'manualRegenerating:', manualRegenerating.value, 'waitingForNewManual:', waitingForNewManual.value, 'newManualContent长度:', newManualContent.value.length);
                                formDataReceived = data.data;
                                if (data.data.type === 'CODE_PLAN') {
                                    console.log('Feedback loop - Received CODE_PLAN:', data.data.content);
                                    // 开启代码规划侧边栏
                                    const planObj = data.data.content;
                                    codePlanData.value = planObj;
                                    selectedCodePlanTab.value = 0; // 重置到项目结构 Tab
                                    showCodePlanDetail.value = true;
                                    showManualDetail.value = false;
                                    showPrdDetail.value = false;

                                    // 记录当前消息，以便追踪进度条
                                    if (streamMessageId) {
                                        const aiMsg = messages.value.find(m => m.id === streamMessageId);
                                        if (aiMsg) {
                                            aiMsg.selectedStep = 0;
                                            aiMsg.codePlanData = planObj; // 同步数据到消息对象
                                            aiMsg.steps = [
                                                { name: '生成项目框架', status: 'completed', icon: 'fa-folder-tree', content: '' },
                                                { name: '生成核心源码', status: 'pending', icon: 'fa-code', content: '' },
                                                { name: '代码手册整理', status: 'pending', icon: 'fa-book-open', content: '' },
                                                { name: '生成完整手册', status: 'pending', icon: 'fa-file-alt', content: '' }
                                            ];
                                            currentCodeGeneratingMessage.value = aiMsg;
                                        }
                                    }
                                 } else if (data.data.type === 'FORM_DATA') {
                                     console.log('收到 Form Data:', data.data.content);
                                     applicationFormData.value = data.data.content;
                                     // 更新archiveResult以确保预览和下载链接正常工作
                                     if (!archiveResult.value) {
                                         archiveResult.value = {};
                                     }
                                     archiveResult.value.application_form_url = data.data.file_url;
                                     if (currentApplicationFormMessage.value) {
                                         const msg = currentApplicationFormMessage.value;
                                         if (msg.steps) {
                                             // 更新步骤状态
                                             msg.steps[0].status = 'completed';
                                             msg.steps[1].status = 'completed';
                                             msg.selectedStep = 1;
                                             // 更新消息内容为完成状态
                                             msg.content = '软著申请的全部材料已经生成完成，请按需下载。';
                                         }
                                     }
                                     // 重置流程状态，确保任务结束
                                     currentStep.value = 1;
                                     isLoading.value = false;
                                 } else if (data.data.type === 'CODE_GEN_PLAN') {
                                    console.log('收到 Code Gen Plan:', data.data.content);
                                    codeGenPlanData.value = data.data.content;
                                    if (data.data.content?.files_status) {
                                        codeGenFileStatus.value = data.data.content.files_status;
                                    }
                                } else if (manualRegenerating.value && data.data.type === 'MANUAL') {
                                    if (waitingForNewManual.value) {
                                        console.log('--- 忽略陈旧状态的 MSG_FORM (图谱恢复时重放的旧数据) ---');
                                        waitingForNewManual.value = false;
                                        // 仅关闭反馈输入框等 UI，但不应用任何覆盖数据
                                        showManualFeedback.value = false;
                                        showManualEdit.value = false;
                                        manualFeedback.value = '';
                                    } else {
                                        console.log('--- 收到真正的新版本手册最终数据 ---');
                                        // 这是生成完成后的最终数据
                                        imageMaskCount.value = data.data.image_mask_count || 0;
                                        imgDescriptions.value = data.data.img_descriptions || [];
                                        newImgDescriptions.value = data.data.img_descriptions || [];
                                        formDataReceived = data.data;

                                        // 用清理后的纯净正文覆盖带可能有垃圾标识片段的流式拼接文本
                                        if (data.data.content) {
                                            newManualContent.value = data.data.content;
                                        }
                                    }
                                } else if (action === 'APPROVE' && data.data.type === 'HTML_PREVIEW') {
                                    if (progressInterval) {
                                        clearInterval(progressInterval);
                                        progressInterval = null;
                                    }
                                    htmlGenerating.value = false;
                                    htmlGeneratingProgress.value = 100;
                                    htmlGenerateComplete.value = true;
                                    htmlRegenerating.value = false;
                                    staticHtml.value = data.data.content;
                                    htmlFileId.value = data.data.file_id || '';

                                    // 更新用户手册弹窗 - 网页生成完成
                                    if (currentPrdConfirmedMessage.value) {
                                        currentPrdConfirmedMessage.value.steps[1].status = 'completed';
                                        currentPrdConfirmedMessage.value.steps[1].content = data.data.content;
                                        currentPrdConfirmedMessage.value.steps[2].status = 'in-progress';
                                        currentPrdConfirmedMessage.value.selectedStep = 1; // 首先切换到原型预览步骤

                                        // 同步更新到currentPrdDetailMessage
                                        if (currentPrdDetailMessage.value && currentPrdDetailMessage.value.id === currentPrdConfirmedMessage.value.id) {
                                            currentPrdDetailMessage.value.steps[1].status = 'completed';
                                            currentPrdDetailMessage.value.steps[1].content = data.data.content;
                                            currentPrdDetailMessage.value.steps[2].status = 'in-progress';
                                            currentPrdDetailMessage.value.selectedStep = 1;
                                        }
                                    }

                                    showHtmlPreview.value = false;
                                    showManualFeedback.value = false;
                                    showImageUpload.value = true;
                                } else if (action === 'APPROVE' && data.data.type === 'CODE') {
                                    if (currentCodeGeneratingMessage.value) {
                                        currentCodeGeneratingMessage.value.steps[1].status = 'completed';
                                        currentCodeGeneratingMessage.value.steps[2].status = 'in-progress';
                                        currentCodeGeneratingMessage.value.selectedStep = 2;
                                    }
                                    htmlPhaseLabelLive.value = '';
                                } else if ((action === 'APPROVE' || true) && data.data.type === 'CODE_MANUAL') {
                                    if (currentCodeGeneratingMessage.value) {
                                        currentCodeGeneratingMessage.value.steps[2].status = 'completed';
                                        
                                        const step3 = currentCodeGeneratingMessage.value.steps[3];
                                        step3.status = 'completed';
                                        // 设置说明文档内容
                                        step3.content = data.data.content?.readme_content || '项目说明文档已整理完成';
                                        if (data.data.file_url) {
                                            step3.file_url = data.data.file_url;
                                        }
                                        // 存储提取结果
                                        codeManualResult.value = data.data.content;
                                        // 更新archiveResult以确保预览和下载链接正常工作
                                        if (!archiveResult.value) {
                                            archiveResult.value = {};
                                        }
                                        archiveResult.value.code_manual_url = data.data.content?.file_url || data.data.file_url || getSessionMaterialUrl('code_manual.md');
                                        archiveResult.value.code_manual_content = data.data.content?.manual_final || data.data.content?.readme_content;
                                        currentCodeGeneratingMessage.value.selectedStep = 3;
                                    }
                                    htmlPhaseLabelLive.value = '';
                                    isLoading.value = false;
                                } else if (data.data.type === 'ARCHIVE_DONE') {
                                    archiveResult.value = data.data.content;
                                    // 确保code_manual_url有默认值
                                    if (!archiveResult.value.code_manual_url) {
                                        archiveResult.value.code_manual_url = getSessionMaterialUrl('code_manual.md');
                                    }
                                    // 兼容以前的 display 变量名，确保 index.html 渲染正确
                                    codeManualResult.value = { manual_final: data.data.content.code_manual_content, total_lines: '3000+' };
                                    if (currentCodeGeneratingMessage.value) {
                                        currentCodeGeneratingMessage.value.steps[3].status = 'completed';
                                        currentCodeGeneratingMessage.value.selectedStep = 3;
                                    }
                                    isLoading.value = false;
                                } else if (action === 'APPROVE' && data.data.type === 'IMAGE_UPLOAD') {
                                    htmlRegenerating.value = false;
                                    manualRegenerating.value = false;

                                    // 更新用户手册弹窗
                                    if (currentPrdConfirmedMessage.value) {
                                        currentPrdConfirmedMessage.value.steps[2].content = '请为您上传说明书所需的系统截图';
                                        currentPrdConfirmedMessage.value.selectedStep = 2;
                                        // 同步更新到currentPrdDetailMessage
                                        if (currentPrdDetailMessage.value && currentPrdDetailMessage.value.id === currentPrdConfirmedMessage.value.id) {
                                            currentPrdDetailMessage.value.steps[2].content = '请为您上传说明书所需的系统截图';
                                            currentPrdDetailMessage.value.selectedStep = 2;
                                        }
                                    }
                                } else if (action === 'APPROVE' && data.data.type === 'MANUAL_FINAL') {
                                    // 收到带有完整图像和最终保存文件的手册文本
                                    if (currentPrdConfirmedMessage.value) {
                                        currentPrdConfirmedMessage.value.steps[3].content = data.data.content;
                                        currentPrdConfirmedMessage.value.steps[3].status = 'completed';
                                        currentPrdConfirmedMessage.value.selectedStep = 3;

                                        // 附加文件下载链接
                                        if (data.data.file_url) {
                                            currentPrdConfirmedMessage.value.steps[3].file_url = data.data.file_url;
                                        }

                                        if (currentPrdDetailMessage.value && currentPrdDetailMessage.value.id === currentPrdConfirmedMessage.value.id) {
                                            currentPrdDetailMessage.value.steps[3].content = data.data.content;
                                            currentPrdDetailMessage.value.steps[3].status = 'completed';
                                            currentPrdDetailMessage.value.selectedStep = 3;
                                            if (data.data.file_url) {
                                                currentPrdDetailMessage.value.steps[3].file_url = data.data.file_url;
                                            }
                                        }
                                    }
                                }
                                
                                // 处理申请表生成流式内容
                                if (data.event === 'form_chunk' && data.data && data.data.content) {
                                    if (currentApplicationFormMessage.value) {
                                        // 累加申请表内容到第一个步骤
                                        if (!currentApplicationFormMessage.value.steps[0].content) {
                                            currentApplicationFormMessage.value.steps[0].content = '';
                                        }
                                        currentApplicationFormMessage.value.steps[0].content += data.data.content;
                                    }
                                }
                                
                                // 处理申请表数据完成事件
                                if (data.event === 'msg_form' && data.data && data.data.type === 'FORM_DATA') {
                                    if (currentApplicationFormMessage.value) {
                                        currentApplicationFormMessage.value.steps[0].status = 'completed';
                                        currentApplicationFormMessage.value.steps[1].status = 'completed';
                                        currentApplicationFormMessage.value.selectedStep = 1;
                                        currentApplicationFormMessage.value.formData = data.data.content;
                                        currentApplicationFormMessage.value.fileUrl = data.data.file_url;
                                    }
                                    // 显示申请表完成提示
                                    addMessage('assistant', '软著申请的全部材料已经生成完成，请按需下载。');
                                }
                                
                                else if (data.event === 'error') {
                                    console.error('收到后端错误事件 (Feedback Loop):', data.data?.message);
                                    addMessage('assistant', `抱歉，生成过程中遇到了错误：${data.data?.message || '未知错误'}`);
                                    isLoading.value = false;
                                    manualRegenerating.value = false;
                                }
                            }

                            if (data.event_type === 'MSG_FINAL') {
                                if (streamMessageId !== null) {
                                    const finalMsgIndex = messages.value.findIndex(m => m.id === streamMessageId);
                                    if (finalMsgIndex !== -1) {
                                        const oldMsg = messages.value[finalMsgIndex];
                                        oldMsg.isStreaming = false;
                                        oldMsg.displayContent = parseMarkdown(oldMsg.content);
                                    }
                                }
                                isLoading.value = false;
                            }
                        } catch (e) {
                            console.error('Error parsing stream data:', e);
                            console.error('Raw data string:', dataStr);
                        }
                    }

                    if (done) {
                        console.log('HTTP 流读取完毕，手动生成过程彻底结束。');

                        // 更新代码生成气泡为完成状态
                        if (currentCodeGeneratingMessage.value) {
                            currentCodeGeneratingMessage.value.steps.forEach(s => s.status = 'completed');
                            currentCodeGeneratingMessage.value.selectedStep = 3;
                            currentCodeGeneratingMessage.value.displayContent = '源代码及手册生成完毕。';
                        }

                        if (manualRegenerating.value) {
                            // 结算最终状态
                            if (formDataReceived && formDataReceived.type === 'MANUAL') {
                                // 确保 currentPrdConfirmedMessage 得到最终结果更新 (使用彻底清理的 formDataReceived.content)
                                if (currentPrdConfirmedMessage.value) {
                                    currentPrdConfirmedMessage.value.steps[0].content = formDataReceived.content;
                                    currentPrdConfirmedMessage.value.steps[0].status = 'completed';
                                }
                                newManualContent.value = formDataReceived.content;
                            }

                            // 给一点缓冲时间让最后一段文字渲染
                            setTimeout(() => {
                                manualRegenerating.value = false;
                                showManualVersionSelect.value = true;
                                showManualDetail.value = true;
                                console.log('模式切换：由 regenerating 切换至 version-select');
                            }, 400);
                        }
                        break;
                    }
                }

            } catch (error) {
                if (action === 'APPROVE' && progressInterval) {
                    clearInterval(progressInterval);
                    progressInterval = null;
                }
                htmlGenerating.value = false;
                htmlGenerateComplete.value = false;
                // 只有在非 REJECT 操作时才重置 manualRegenerating
                if (action !== 'REJECT') {
                    manualRegenerating.value = false;
                }
                addMessage('assistant', `提交反馈失败: ${error.message}`);
            } finally {
                if (action === 'APPROVE' && progressInterval) {
                    clearInterval(progressInterval);
                    progressInterval = null;
                }
                isManualSubmitting.value = false;
                isLoading.value = false;
            }
        };

        const handleManualImageSelect = (event, index) => {
            const file = event.target.files[0];
            if (file) {
                // 创建预览URL并存入 state
                manualImages.value[index] = file;
                console.log(`Image selected for slot ${index}:`, file.name);
            }
        };

        const getImagePreview = (fileOrUrl) => {
            if (!fileOrUrl) return '';
            if (typeof fileOrUrl === 'string') return fileOrUrl;
            if (fileOrUrl instanceof File) {
                return URL.createObjectURL(fileOrUrl);
            }
            return '';
        };

        const getFileName = (fileOrUrl) => {
            if (!fileOrUrl) return '';
            if (fileOrUrl instanceof File) return fileOrUrl.name;
            if (typeof fileOrUrl === 'string') {
                // 从 URL 中提取文件名
                return fileOrUrl.split('/').pop();
            }
            return '已选择现有图片';
        };

        const isLocalFile = (val) => val instanceof File;

        const submitManualImages = async () => {
            if (isManualSubmitting.value) return;
            isManualSubmitting.value = true;

            try {
                const formData = new FormData();
                // 确保按顺序 (1 to imageMaskCount) 添加图片，这样后端解析出的顺序也是对的
                for (let i = 1; i <= imageMaskCount.value; i++) {
                    if (manualImages.value[i]) {
                        // 如果是 File 对象则上传，如果是字符串 URL 则说明之前已经上传过，直接跳过上传但告知后端？
                        // 这里简化处理：如果是 File 对象才 append
                        if (manualImages.value[i] instanceof File) {
                            formData.append(`image_${i}`, manualImages.value[i]);
                        } else if (typeof manualImages.value[i] === 'string') {
                            // 已经上传过的 URL，我们可以记录下来，在下一步直接传给 feedback
                            // 但为了简单，目前我们假设每次都会重新选择或我们把 URL 也传给后端处理
                            formData.append(`image_url_${i}`, manualImages.value[i]);
                        }
                    }
                }

                const response = await fetchWithSession('/api/manual/images/upload', {
                    method: 'POST',
                    body: formData
                });

                if (response.ok) {
                    const data = await response.json();
                    showImageUpload.value = false;

                    // 更新步骤状态进入生成最终内容
                    if (currentPrdConfirmedMessage.value) {
                        currentPrdConfirmedMessage.value.steps[2].status = 'completed';
                        currentPrdConfirmedMessage.value.steps[2].content = '图片上传成功';
                        currentPrdConfirmedMessage.value.steps[3].status = 'in-progress';
                        currentPrdConfirmedMessage.value.selectedStep = 3;
                        if (currentPrdDetailMessage.value && currentPrdDetailMessage.value.id === currentPrdConfirmedMessage.value.id) {
                            currentPrdDetailMessage.value.steps[2].status = 'completed';
                            currentPrdDetailMessage.value.steps[2].content = '图片上传成功';
                            currentPrdDetailMessage.value.steps[3].status = 'in-progress';
                            currentPrdDetailMessage.value.selectedStep = 3;
                        }
                    }

                    // 取消 isManualSubmitting 以便 submitManualFeedback 执行
                    isManualSubmitting.value = false;

                    // 调用流式生成 final manual
                    await submitManualFeedback('APPROVE', JSON.stringify({ images: data.image_urls }));

                } else {
                    throw new Error('上传失败');
                }
            } catch (error) {
                addMessage('assistant', `图片上传失败: ${error.message}`);
            } finally {
                isManualSubmitting.value = false;
            }
        };

        const handleFileSelect = (event) => {
            const files = Array.from(event.target.files);
            uploadedFiles.value = [...uploadedFiles.value, ...files];
            event.target.value = '';
        };

        const handleDrop = (event) => {
            dragOver.value = false;
            const files = Array.from(event.dataTransfer.files);
            uploadedFiles.value = [...uploadedFiles.value, ...files];
        };

        const removeFile = (index) => {
            uploadedFiles.value.splice(index, 1);
        };

        const uploadFiles = async () => {
            if (uploadedFiles.value.length === 0) {
                addMessage('assistant', '请先选择文件');
                return;
            }

            isLoading.value = true;

            try {
                const formData = new FormData();
                uploadedFiles.value.forEach(file => {
                    formData.append('files', file);
                });

                const response = await fetchWithSession('/api/upload/files', {
                    method: 'POST',
                    body: formData
                });

                if (response.ok) {
                    const data = await response.json();
                    addMessage('assistant', `文件上传成功！已上传 ${data.uploadedCount} 个文件。`);
                    showFileUpload.value = false;
                    uploadedFiles.value = [];
                } else {
                    throw new Error('文件上传失败');
                }
            } catch (error) {
                addMessage('assistant', `文件上传失败: ${error.message}`);
            } finally {
                isLoading.value = false;
            }
        };

        const skipUpload = () => {
            showFileUpload.value = false;
            addMessage('user', '跳过文件上传');
            sendMessage();
        };

        const formatFileSize = (bytes) => {
            if (bytes === 0) return '0 Bytes';
            const k = 1024;
            const sizes = ['Bytes', 'KB', 'MB', 'GB'];
            const i = Math.floor(Math.log(bytes) / Math.log(k));
            return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
        };

        // 自动调整输入框高度
        watch(inputText, () => {
            const textarea = document.getElementById('message-input');
            if (textarea) {
                textarea.style.height = 'auto';
                textarea.style.height = Math.min(textarea.scrollHeight, 120) + 'px';
            }
        });

        watch(
            () => buildSessionSnapshot(),
            () => {
                scheduleSessionPersistence();
            },
            { deep: true }
        );

        // 选择 prd_confirmed 气泡中的步骤
        const selectPrdStep = (msg, stepIndex) => {
            msg.selectedStep = stepIndex;
        };

        const toggleCodePlanDetail = (msg) => {
            console.log('toggleCodePlanDetail called with:', msg ? 'msg' : 'null');
            if (msg) {
                currentCodeGeneratingMessage.value = msg;
                // 从消息对象中还原 codePlanData，确保历史气泡也能正确展示详情
                if (msg.codePlanData) {
                    codePlanData.value = msg.codePlanData;
                } else if (msg.id === currentCodeGeneratingMessage.value?.id && codePlanData.value) {
                    // 如果消息对象里没有但全局里有（可能是刚生成的），则同步回去
                    msg.codePlanData = codePlanData.value;
                }
                showCodePlanDetail.value = true;
                showManualDetail.value = false;
                showPrdDetail.value = false;
                // 重置选中的步骤为当前点击的步骤
                // if (msg.selectedStep === undefined) msg.selectedStep = 0; 
            } else {
                showCodePlanDetail.value = false;
            }
        };

        const submitCodePlanFeedback = async (action) => {
            if (isSubmitting.value) return;
            isSubmitting.value = true;
            
            try {
                const response = await fetchWithSession('/api/prd/feedback', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ action: action, content: '' })
                });

                if (!response.body) {
                    throw new Error('Response body is null');
                }

                if (action === 'APPROVE') {
                    showCodePlanDetail.value = false;
                    // 更新进度气泡：框架完成，进入代码生成
                    if (currentCodeGeneratingMessage.value) {
                        currentCodeGeneratingMessage.value.steps[0].status = 'completed';
                        currentCodeGeneratingMessage.value.steps[1].status = 'in-progress';
                        currentCodeGeneratingMessage.value.selectedStep = 1;
                    }
                }

                const reader = response.body.getReader();
                const decoder = new TextDecoder('utf-8');
                let buffer = '';

                while (true) {
                    const { done, value } = await reader.read();
                    if (value) {
                        buffer += decoder.decode(value, { stream: true });
                    }

                    const sseMessages = buffer.split('\n\n');
                    buffer = sseMessages.pop();

                    for (const msg of sseMessages) {
                        if (!msg.startsWith('data:')) continue;
                        const dataStr = msg.slice(5).trim();
                        if (!dataStr) continue;

                        try {
                            const data = JSON.parse(dataStr);
                            // 直接复用 sendMessage 的消息处理逻辑，这里是通过 event 分发
                            handleStreamEvent(data, action);
                        } catch (e) {
                            console.error('Error parsing stream data in submitCodePlanFeedback:', e);
                        }
                    }

                    if (done) break;
                }
            } catch (error) {
                console.error('Failed to submit code plan feedback:', error);
            } finally {
                isSubmitting.value = false;
            }
        };


        // 切换 prd_confirmed 气泡的详情视图
        const togglePrdDetail = (msg) => {
            console.log('togglePrdDetail called with:', msg ? msg.id : 'null');
            if (msg && msg.id) {
                currentPrdDetailMessage.value = msg;
                showPrdDetail.value = true;
                showManualDetail.value = false;
                showCodePlanDetail.value = false;
            } else {
                showPrdDetail.value = false;
                showManualDetail.value = false;
                showCodePlanDetail.value = false;
            }
        };

        // 切换用户手册详情视图
        const toggleManualDetail = (msg) => {
            console.log('toggleManualDetail called with:', msg ? msg.id : 'null');
            if (msg && msg.id) {
                currentPrdDetailMessage.value = msg;
                showManualDetail.value = true;
                showPrdDetail.value = false;
                showCodePlanDetail.value = false;
            } else {
                showManualDetail.value = false;
                showPrdDetail.value = false;
                showCodePlanDetail.value = false;
            }
        };

        onMounted(async () => {
            await restorePersistedSession();
            scrollToBottom();
            // 初始化输入框高度
            const textarea = document.getElementById('message-input');
            if (textarea) {
                textarea.style.height = 'auto';
                textarea.style.height = textarea.scrollHeight + 'px';
            }
        });

        return {
            sessionId,
            messages,
            inputText,
            selectedModel,
            isLoading,
            currentStep,
            historyRecords,
            resumeStatus,
            isResumingTask,
            loadHistory,
            renameHistoryRecord,
            deleteHistoryRecord,
            continueSessionTask,
            showPrdFeedback,
            showPrdEdit,
            prdContent,
            prdFeedback,
            showPrdCompare,
            originalPrd,
            rewritePrd,
            isPrdSubmitting,
            prdRegenerating,
            prdRegenerateComplete,
            prdGenerateComplete,
            prdMessageId,
            showFileUpload,
            dragOver,
            uploadedFiles,
            fileInput,
            handleKeyPress,
            sendMessage,
            handleManualImageSelect,
            submitManualImages,
            staticHtml,
            showHtmlPreview,
            showImageUpload,
            manualImages,
            imageMaskCount,
            manualRegenerating,
            htmlRegenerating,
            htmlFileId,
            htmlGeneratingProgress,
            htmlGenerating,
            htmlGenerateComplete,
            htmlPlanData,
            htmlStepsCompleted,
            htmlStepsCurrent,
            htmlPhaseLabelLive,
            showPlanDetail,
            showStepsDetail,
            currentCodeGeneratingMessage,
            showCodePlanDetail,
            applicationFormMd,
            codePlanData,
            codeGenPlanData,
            codeGenProgress,
            codeGenPhaseLabel,
            codeGenFileStatus,
            codeManualResult,
            archiveResult,
            codeExtractionFrontendProgress,
            codeExtractionBackendProgress,
            codeExtractionMergeProgress,
            toggleCodePlanDetail,
            submitCodePlanFeedback,
            resetChat,
            saveSession,
            downloadMaterials,
            submitPrdFeedback,
            selectPrdVersion,
            submitManualFeedback,
            handleFileSelect,
            handleDrop,
            removeFile,
            uploadFiles,
            skipUpload,
            formatFileSize,
            parseMarkdown,
            displayCodeManual,
            handleContainerScroll,
            showRequirementConfirm,
            editRequirement,
            isSubmitting,
            showReadonlyRequirement,
            readonlyRequirementContent,
            toggleReadonlyRequirement,
            requirementConfirmed,
            requirementGenerationComplete,
            showCoordinateMessage,
            coordinateMessageContent,
            toggleCoordinateMessage,
            submitRequirement,
            cancelRequirement,
            showManualFeedback,
            showManualEdit,
            manualEditMode,
            manualContent,
            manualFeedback,
            isManualSubmitting,
            selectPrdStep,
            togglePrdDetail,
            showPrdDetail,
            toggleManualDetail,
            showManualDetail,
            currentPrdDetailMessage,
            startManualFeedbackEdit,
            startManualDirectEdit,
            cancelManualEdit,
            imgDescriptions,
            newImgDescriptions,
            originalImgDescriptions,
            showManualVersionSelect,
            selectedManualVersion,
            originalManualContent,
            newManualContent,
            waitingForNewManual,
            confirmManualVersion,
            getImagePreview,
            getFileName,
            isLocalFile,
            requirementViewMode,
            editablePreviewRef,
            showManualConfirm,
            manualViewMode,
            manualActiveTab,
            submitManual,
            cancelManualConfirm,
            generateApplicationForm,
            getSessionMaterialUrl
        };
    }
});

// 挂载应用并暴露到 window
const vm = app.mount('#app');
window.app = vm;
