// Report Interactions JavaScript

// Toggle task card expansion
function toggleTask(header) {
    const card = header.closest('.task-card');
    card.classList.toggle('expanded');
}

// Toggle log block
function toggleLog(summary) {
    // Handle both log-block and task-log-summary
    if (summary.classList.contains('task-log-summary')) {
        summary.classList.toggle('expanded');
    } else {
        const block = summary.closest('.log-block');
        if (block) {
            block.classList.toggle('open');
        }
    }
}

// Open log modal from hidden textarea
function openLogModalFromBtn(btn, title) {
    const hidden = btn.previousElementSibling;
    if (hidden && hidden.classList.contains('log-content-hidden')) {
        const content = hidden.innerHTML;  // Use innerHTML for highlighted content
        openLogModal(title, content);
    }
}

// Open log modal
function openLogModal(title, content) {
    // Create modal if not exists
    let modal = document.getElementById('log-modal');
    if (!modal) {
        modal = document.createElement('div');
        modal.id = 'log-modal';
        modal.className = 'modal-overlay';
        modal.innerHTML = `
            <div class="modal-box">
                <div class="modal-header">
                    <span class="modal-title"></span>
                    <button class="modal-close" onclick="closeLogModal()">×</button>
                </div>
                <div class="modal-content">
                    <pre class="modal-log-text"></pre>
                </div>
            </div>
        `;
        document.body.appendChild(modal);

        // Close on overlay click
        modal.addEventListener('click', (e) => {
            if (e.target === modal) {
                closeLogModal();
            }
        });
    }

    // Set content (use innerHTML for highlighted spans)
    modal.querySelector('.modal-title').textContent = title;
    const logText = modal.querySelector('.modal-log-text');
    logText.innerHTML = content;

    // Reset scroll position to top
    modal.querySelector('.modal-content').scrollTop = 0;

    // Show modal
    modal.classList.add('active');
}

// Close log modal
function closeLogModal() {
    const modal = document.getElementById('log-modal');
    if (modal) {
        modal.classList.remove('active');
    }
}

// Filter tasks
function filterTasks(type) {
    const cards = document.querySelectorAll('.task-card');
    const buttons = document.querySelectorAll('.filter-btn');

    buttons.forEach(btn => btn.classList.remove('active'));
    event.target.classList.add('active');

    cards.forEach(card => {
        if (type === 'all') {
            card.style.display = 'block';
        } else {
            card.style.display = card.classList.contains(type) ? 'block' : 'none';
        }
    });
}

// Expand all logs in a task
function expandAllLogs(card) {
    card.querySelectorAll('.log-block').forEach(block => {
        block.classList.add('open');
    });
}

// Collapse all logs in a task
function collapseAllLogs(card) {
    card.querySelectorAll('.log-block').forEach(block => {
        block.classList.remove('open');
    });
}

// Keyboard navigation
document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
        // Close modal if open
        closeLogModal();
        // Collapse all task cards
        document.querySelectorAll('.task-card.expanded').forEach(card => {
            card.classList.remove('expanded');
        });
    }
    if (e.key === 'e' && e.ctrlKey) {
        document.querySelectorAll('.task-card').forEach(card => {
            card.classList.add('expanded');
            expandAllLogs(card);
        });
    }
});