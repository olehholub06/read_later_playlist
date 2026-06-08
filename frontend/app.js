const { createApp, ref, computed, onMounted, onUnmounted, reactive, watch } = Vue;

createApp({
    setup() {
        const newUrl = ref('');
        const videos = ref([]);
        const isSubmitting = ref(false);
        const error = ref('');
        let pollInterval = null;

        // Auth state
        const token = ref(localStorage.getItem('token') || '');
        const currentUser = ref(localStorage.getItem('username') || '');
        const isAdmin = ref(localStorage.getItem('isAdmin') === 'true');
        const isRegistering = ref(false);
        const isSubmittingAuth = ref(false);
        const authError = ref('');
        const authForm = ref({ username: '', password: '' });

        // Filter, Sort, and Search state
        const showFavoritesOnly = ref(false);
        const sortBy = ref('newest'); // 'newest' or 'oldest'
        const searchQuery = ref('');
        
        // Theme state
        const storedTheme = localStorage.getItem('theme');
        const defaultTheme = storedTheme || (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
        const theme = ref(defaultTheme);

        const toggleTheme = () => {
            theme.value = theme.value === 'dark' ? 'light' : 'dark';
        };

        watch(theme, (newTheme) => {
            document.documentElement.setAttribute('data-theme', newTheme);
            localStorage.setItem('theme', newTheme);
        }, { immediate: true });

        // UI state
        const expandedVideos = reactive({});
        const showAdminPanel = ref(false);
        
        // Admin state
        const adminUsers = ref([]);
        const adminVideos = ref([]);

        const authHeaders = () => ({
            'Authorization': `Bearer ${token.value}`
        });

        const handleAuth = async () => {
            isSubmittingAuth.value = true;
            authError.value = '';
            try {
                if (isRegistering.value) {
                    const res = await fetch('/api/register', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({
                            username: authForm.value.username,
                            password: authForm.value.password
                        })
                    });
                    if (!res.ok) {
                        const data = await res.json();
                        throw new Error(data.detail || 'Registration failed');
                    }
                }
                
                // Login (OAuth2 form data format)
                const formData = new URLSearchParams();
                formData.append('username', authForm.value.username);
                formData.append('password', authForm.value.password);
                
                const res = await fetch('/api/login', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
                    body: formData
                });
                
                if (!res.ok) {
                    const data = await res.json();
                    throw new Error(data.detail || 'Login failed');
                }
                
                const data = await res.json();
                token.value = data.access_token;
                currentUser.value = authForm.value.username;
                isAdmin.value = data.is_admin === true;
                
                localStorage.setItem('token', token.value);
                localStorage.setItem('username', currentUser.value);
                localStorage.setItem('isAdmin', isAdmin.value);
                
                authForm.value = { username: '', password: '' };
                
                fetchVideos();
                startPolling();
            } catch (err) {
                authError.value = err.message;
            } finally {
                isSubmittingAuth.value = false;
            }
        };

        const logout = () => {
            token.value = '';
            currentUser.value = '';
            isAdmin.value = false;
            showAdminPanel.value = false;
            localStorage.removeItem('token');
            localStorage.removeItem('username');
            localStorage.removeItem('isAdmin');
            videos.value = [];
            if (pollInterval) clearInterval(pollInterval);
        };

        const fetchVideos = async () => {
            if (!token.value) return;
            try {
                const response = await fetch('/api/videos', {
                    headers: authHeaders()
                });
                if (response.status === 401) {
                    logout();
                    return;
                }
                if (response.ok) {
                    videos.value = await response.json();
                }
            } catch (err) {
                console.error("Failed to fetch videos", err);
            }
        };

        const addVideo = async () => {
            if (!newUrl.value || !token.value) return;
            
            isSubmitting.value = true;
            error.value = '';
            
            try {
                const response = await fetch('/api/videos', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        ...authHeaders()
                    },
                    body: JSON.stringify({ url: newUrl.value })
                });
                
                if (response.status === 401) {
                    logout();
                    return;
                }
                
                if (response.ok) {
                    newUrl.value = '';
                    const newVid = await response.json();
                    videos.value.unshift(newVid);
                    // Force poll immediately
                    fetchVideos();
                } else {
                    const data = await response.json();
                    error.value = data.detail || 'Failed to add video.';
                }
            } catch (err) {
                error.value = 'Network error. Make sure the server is running.';
            } finally {
                isSubmitting.value = false;
            }
        };

        const deleteVideo = async (id) => {
            if (!token.value) return;
            try {
                const response = await fetch(`/api/videos/${id}`, {
                    method: 'DELETE',
                    headers: authHeaders()
                });
                if (response.ok) {
                    videos.value = videos.value.filter(v => v.id !== id);
                    if (showAdminPanel.value) fetchAdminData();
                } else if (response.status === 401) {
                    logout();
                }
            } catch (err) {
                console.error("Failed to delete video", err);
            }
        };

        const toggleFavorite = async (video) => {
            if (!token.value) return;
            try {
                const response = await fetch(`/api/videos/${video.id}/favorite`, {
                    method: 'PUT',
                    headers: authHeaders()
                });
                if (response.ok) {
                    const updatedVideo = await response.json();
                    const index = videos.value.findIndex(v => v.id === video.id);
                    if (index !== -1) {
                        videos.value[index] = updatedVideo;
                    }
                } else if (response.status === 401) {
                    logout();
                }
            } catch (err) {
                console.error("Failed to toggle favorite", err);
            }
        };

        const toggleExpand = (videoId) => {
            expandedVideos[videoId] = !expandedVideos[videoId];
        };

        const formatStatus = (status) => {
            if (status === 'ready') return 'Ready to Read';
            if (status === 'processing') return 'Processing...';
            if (status === 'error') return 'Error';
            return status;
        };

        // Computed property for filtering and sorting
        const displayedVideos = computed(() => {
            let filtered = videos.value;
            
            if (showFavoritesOnly.value) {
                filtered = filtered.filter(v => v.is_favorite);
            }

            if (searchQuery.value) {
                const q = searchQuery.value.toLowerCase();
                filtered = filtered.filter(v => v.title.toLowerCase().includes(q));
            }
            
            return filtered.slice().sort((a, b) => {
                const dateA = new Date(a.created_at).getTime();
                const dateB = new Date(b.created_at).getTime();
                if (sortBy.value === 'newest') {
                    return dateB - dateA;
                } else {
                    return dateA - dateB;
                }
            });
        });

        // Admin functionality
        const fetchAdminData = async () => {
            if (!isAdmin.value || !token.value) return;
            try {
                const [uRes, vRes] = await Promise.all([
                    fetch('/api/admin/users', { headers: authHeaders() }),
                    fetch('/api/admin/videos', { headers: authHeaders() })
                ]);
                if (uRes.ok && vRes.ok) {
                    adminUsers.value = await uRes.json();
                    adminVideos.value = await vRes.json();
                } else if (uRes.status === 401 || vRes.status === 401) {
                    logout();
                }
            } catch (err) {
                console.error("Failed to fetch admin data", err);
            }
        };

        const deleteAdminUser = async (id) => {
            if (!confirm("Are you sure you want to delete this user and all their videos?")) return;
            try {
                const res = await fetch(`/api/admin/users/${id}`, {
                    method: 'DELETE',
                    headers: authHeaders()
                });
                if (res.ok) fetchAdminData();
            } catch (err) {
                console.error("Failed to delete user", err);
            }
        };

        const deleteAdminVideo = async (id) => {
            if (!confirm("Are you sure you want to delete this video?")) return;
            try {
                const res = await fetch(`/api/admin/videos/${id}`, {
                    method: 'DELETE',
                    headers: authHeaders()
                });
                if (res.ok) fetchAdminData();
            } catch (err) {
                console.error("Failed to delete video", err);
            }
        };

        watch(showAdminPanel, (val) => {
            if (val) fetchAdminData();
        });

        // Polling to update status of processing videos
        const startPolling = () => {
            if (pollInterval) clearInterval(pollInterval);
            pollInterval = setInterval(async () => {
                if (!token.value) return;
                const hasProcessing = videos.value.some(v => v.status === 'processing');
                if (hasProcessing) {
                    await fetchVideos();
                }
                if (showAdminPanel.value) {
                    const adminHasProcessing = adminVideos.value.some(v => v.status === 'processing');
                    if (adminHasProcessing) await fetchAdminData();
                }
            }, 3000);
        };

        onMounted(() => {
            if (token.value) {
                fetchVideos();
                if (isAdmin.value && showAdminPanel.value) fetchAdminData();
                startPolling();
            }
        });

        onUnmounted(() => {
            if (pollInterval) clearInterval(pollInterval);
        });

        return {
            newUrl,
            videos,
            displayedVideos,
            isSubmitting,
            error,
            token,
            currentUser,
            isAdmin,
            isRegistering,
            isSubmittingAuth,
            authError,
            authForm,
            showFavoritesOnly,
            sortBy,
            searchQuery,
            expandedVideos,
            showAdminPanel,
            adminUsers,
            adminVideos,
            handleAuth,
            logout,
            addVideo,
            deleteVideo,
            toggleFavorite,
            toggleExpand,
            formatStatus,
            deleteAdminUser,
            deleteAdminVideo,
            theme,
            toggleTheme
        };
    }
}).mount('#app');
