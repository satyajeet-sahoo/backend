import os
import csv
import hashlib
from flask import Flask, request, jsonify
from datetime import datetime, timezone
from flask_cors import CORS

# === Configuration ===
USER_DATA_FILE = 'users.csv'
PROPOSAL_DATA_FILE = 'proposals.csv'
COMMENT_DATA_FILE = 'comments.csv'
VOTE_DATA_FILE = 'votes.csv'
REPORT_DATA_FILE = 'reports.csv'
NOTIFICATIONS_DATA_FILE = 'notifications.csv'
REPORT_THRESHOLD = 4

def initialize_data_files():
    if not os.path.exists(USER_DATA_FILE):
        with open(USER_DATA_FILE, 'w', newline='', encoding='utf-8') as f:
            csv.writer(f).writerow(['username', 'email', 'password_hash'])
    if not os.path.exists(PROPOSAL_DATA_FILE):
        with open(PROPOSAL_DATA_FILE, 'w', newline='', encoding='utf-8') as f:
            csv.writer(f).writerow(['id', 'title', 'description', 'author_username', 'likes', 'dislikes'])
    if not os.path.exists(COMMENT_DATA_FILE):
        with open(COMMENT_DATA_FILE, 'w', newline='', encoding='utf-8') as f:
            csv.writer(f).writerow(['id', 'proposal_id', 'parent_id', 'text', 'author_username', 'likes', 'dislikes', 'tag'])
    if not os.path.exists(VOTE_DATA_FILE):
        with open(VOTE_DATA_FILE, 'w', newline='', encoding='utf-8') as f:
            csv.writer(f).writerow(['username', 'item_type', 'item_id', 'vote_type'])
    if not os.path.exists(REPORT_DATA_FILE):
        with open(REPORT_DATA_FILE, 'w', newline='', encoding='utf-8') as f:
            csv.writer(f).writerow(['item_type', 'item_id', 'reporter_username'])
    if not os.path.exists(NOTIFICATIONS_DATA_FILE):
        with open(NOTIFICATIONS_DATA_FILE, 'w', newline='', encoding='utf-8') as f:
            csv.writer(f).writerow(['id', 'recipient_username', 'actor_username', 'action', 'proposal_id', 'proposal_title', 'comment_id', 'timestamp', 'is_read'])

def get_next_id(filename):
    if not os.path.exists(filename) or os.path.getsize(filename) == 0:
        return 1
    with open(filename, 'r', newline='', encoding='utf-8') as f:
        reader = csv.reader(f)
        header = next(reader, None)
        if not header:
            return 1
        last_id = 0
        for row in reader:
            try:
                if row:
                    last_id = int(row[0])
            except (ValueError, IndexError):
                continue
        return last_id + 1

def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def create_app():
    app = Flask(__name__)
    # Allow CORS for your InfinityFree frontend
    frontend_origin = os.getenv('FRONTEND_ORIGIN', '*')
    CORS(app, resources={r"/*": {"origins": frontend_origin}})

    @app.route('/health')
    def health():
        return jsonify({'ok': True})

    @app.route('/signup', methods=['POST'])
    def signup():
        username = request.form['username']
        if len(username) != 8:
            return jsonify({'success': False, 'message': 'Username must be 8 characters.'})
        with open(USER_DATA_FILE, 'r', encoding='utf-8') as f:
            if any(row and row[0] == username for row in csv.reader(f)):
                return jsonify({'success': False, 'message': 'Username already exists.'})
        password_hash = hash_password(request.form['password'])
        with open(USER_DATA_FILE, 'a', newline='', encoding='utf-8') as f:
            csv.writer(f).writerow([username, request.form['email'], password_hash])
        return jsonify({'success': True, 'username': username})

    @app.route('/login', methods=['POST'])
    def login():
        username = request.form['username']
        password_hash = hash_password(request.form['password'])
        with open(USER_DATA_FILE, 'r', encoding='utf-8') as f:
            reader = csv.reader(f)
            next(reader)
            for row in reader:
                if row and row[0] == username and row[2] == password_hash:
                    return jsonify({'success': True, 'username': username})
        return jsonify({'success': False, 'message': 'Invalid username or password.'})

    @app.route('/proposals/<int:proposal_id>', methods=['GET', 'PUT', 'DELETE'])
    def handle_single_proposal(proposal_id):
        if request.method == 'GET':
            with open(PROPOSAL_DATA_FILE, 'r', newline='', encoding='utf-8') as f:
                for row in csv.DictReader(f):
                    if row and int(row['id']) == proposal_id:
                        row['likes'] = int(row.get('likes', 0))
                        row['dislikes'] = int(row.get('dislikes', 0))
                        return jsonify(row)
            return jsonify({'success': False, 'message': 'Proposal not found'}), 404

        data = request.json
        username = data.get('author_username')
        rows, header = [], []

        with open(PROPOSAL_DATA_FILE, 'r', newline='', encoding='utf-8') as f:
            reader = csv.reader(f)
            header = next(reader)
            rows = list(reader)
        
        found_idx = -1
        for i, row in enumerate(rows):
            if int(row[0]) == proposal_id:
                if row[3] != username:
                    return jsonify({'success': False, 'message': 'Unauthorized'}), 403
                found_idx = i
                break
                
        if found_idx == -1:
            return jsonify({'success': False, 'message': 'Proposal not found'}), 404

        if request.method == 'PUT':
            rows[found_idx][1] = data['title']
            rows[found_idx][2] = data['description']
            with open(PROPOSAL_DATA_FILE, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow(header)
                writer.writerows(rows)
            return jsonify(dict(zip(header, rows[found_idx])))

        if request.method == 'DELETE':
            del rows[found_idx]
            with open(PROPOSAL_DATA_FILE, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow(header)
                writer.writerows(rows)
            
            # Delete associated comments
            comment_rows, comment_header = [], []
            with open(COMMENT_DATA_FILE, 'r', newline='', encoding='utf-8') as f:
                reader = csv.reader(f)
                comment_header = next(reader)
                comment_rows = [row for row in reader if int(row[1]) != proposal_id]
            with open(COMMENT_DATA_FILE, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow(comment_header)
                writer.writerows(comment_rows)

            return jsonify({'success': True})

    @app.route('/comments/<int:comment_id>', methods=['PUT', 'DELETE'])
    def handle_single_comment(comment_id):
        data = request.json
        username = data.get('author_username')
        rows, header = [], []
        
        with open(COMMENT_DATA_FILE, 'r', newline='', encoding='utf-8') as f:
            reader = csv.reader(f)
            header = next(reader)
            rows = list(reader)

        found_idx = -1
        for i, row in enumerate(rows):
            if int(row[0]) == comment_id:
                if row[4] != username:
                    return jsonify({'success': False, 'message': 'Unauthorized'}), 403
                found_idx = i
                break
                
        if found_idx == -1:
            return jsonify({'success': False, 'message': 'Comment not found'}), 404

        if request.method == 'PUT':
            rows[found_idx][3] = data['text']
        
        if request.method == 'DELETE':
            del rows[found_idx]

        with open(COMMENT_DATA_FILE, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(header)
            writer.writerows(rows)
            
        return jsonify({'success': True})

    @app.route('/proposals', methods=['GET', 'POST'])
    def handle_proposals():
        if request.method == 'GET':
            proposals = []
            if not os.path.exists(PROPOSAL_DATA_FILE):
                return jsonify([])
            with open(PROPOSAL_DATA_FILE, 'r', newline='', encoding='utf-8') as f:
                for row in csv.DictReader(f):
                    if row:
                        row['likes'] = int(row.get('likes', 0))
                        row['dislikes'] = int(row.get('dislikes', 0))
                        proposals.append(row)
            return jsonify(proposals)
        if request.method == 'POST':
            data = request.json
            new_id = get_next_id(PROPOSAL_DATA_FILE)
            with open(PROPOSAL_DATA_FILE, 'a', newline='', encoding='utf-8') as f:
                csv.writer(f).writerow([new_id, data['title'], data['description'], data['author_username'], 0, 0])
            return jsonify({'success': True, 'id': new_id})

    @app.route('/proposals/<int:proposal_id>/comments', methods=['GET'])
    def get_comments(proposal_id):
        comments = []
        if not os.path.exists(COMMENT_DATA_FILE):
            return jsonify([])
        with open(COMMENT_DATA_FILE, 'r', newline='', encoding='utf-8') as f:
            for row in csv.DictReader(f):
                if row and row.get('proposal_id') and int(row['proposal_id']) == proposal_id:
                    row['likes'] = int(row.get('likes', 0))
                    row['dislikes'] = int(row.get('dislikes', 0))
                    comments.append(row)
        return jsonify(comments)

    @app.route('/proposals/<int:proposal_id>/comments', methods=['POST'])
    def post_comment(proposal_id):
        data = request.json
        author_username = data['author_username']
        parent_id = data.get('parent_id')
        new_id = get_next_id(COMMENT_DATA_FILE)
        with open(COMMENT_DATA_FILE, 'a', newline='', encoding='utf-8') as f:
            csv.writer(f).writerow([new_id, proposal_id, parent_id, data['text'], author_username, 0, 0, data.get('tag', 'Reply')])
        recipient, action, proposal_author, proposal_title = None, 'reply', None, "a discussion"
        with open(PROPOSAL_DATA_FILE, 'r', newline='', encoding='utf-8') as f:
            for row in csv.DictReader(f):
                if int(row['id']) == proposal_id:
                    proposal_author = row['author_username']
                    proposal_title = row['title']
                    break
        if parent_id:
            with open(COMMENT_DATA_FILE, 'r', newline='', encoding='utf-8') as f:
                for row in csv.DictReader(f):
                    if row['id'] == str(parent_id):
                        recipient = row['author_username']
                        break
        else:
            recipient, action = proposal_author, 'comment'

        if recipient and recipient != author_username:
            notif_id = get_next_id(NOTIFICATIONS_DATA_FILE)
            timestamp = datetime.now(timezone.utc).isoformat()
            with open(NOTIFICATIONS_DATA_FILE, 'a', newline='', encoding='utf-8') as f:
                csv.writer(f).writerow([notif_id, recipient, author_username, action, proposal_id, proposal_title, new_id, timestamp, 'False'])
        return jsonify({'success': True, 'id': new_id})

    @app.route('/vote', methods=['POST'])
    def vote():
        data = request.json
        item_type, item_id, vote_type, username = data['item_type'], int(data['item_id']), data['vote_type'], data['username']
        item_file = PROPOSAL_DATA_FILE if item_type == 'proposal' else COMMENT_DATA_FILE
        author_idx = 3 if item_type == 'proposal' else 4
        likes_idx = 4 if item_type == 'proposal' else 5
        dislikes_idx = 5 if item_type == 'proposal' else 6
        
        all_items, target_row_index = [], -1
        with open(item_file, 'r', newline='', encoding='utf-8') as f:
            all_items = list(csv.reader(f))
        for i, row in enumerate(all_items[1:], 1):
            if row and int(row[0]) == item_id:
                if row[author_idx] == username:
                    return jsonify({'success': False, 'message': "You cannot vote on your own content."}), 403
                target_row_index = i
                break
        if target_row_index == -1:
            return jsonify({'success': False, 'message': 'Item not found'}), 404
        
        all_votes, previous_vote = [], None
        with open(VOTE_DATA_FILE, 'r', newline='', encoding='utf-8') as f:
            reader = csv.reader(f)
            all_votes.append(next(reader))
            for row in reader:
                if row and row[0] == username and row[1] == item_type and int(row[2]) == item_id:
                    previous_vote = row[3]
                else:
                    all_votes.append(row)
        
        likes, dislikes = int(all_items[target_row_index][likes_idx]), int(all_items[target_row_index][dislikes_idx])
        if previous_vote == 'like':
            likes -= 1
        elif previous_vote == 'dislike':
            dislikes -= 1
        if previous_vote != vote_type:
            if vote_type == 'like':
                likes += 1
            elif vote_type == 'dislike':
                dislikes += 1
            all_votes.append([username, item_type, str(item_id), vote_type])
        
        all_items[target_row_index][likes_idx] = str(max(0, likes))
        all_items[target_row_index][dislikes_idx] = str(max(0, dislikes))
        
        with open(item_file, 'w', newline='', encoding='utf-8') as f:
            csv.writer(f).writerows(all_items)
        with open(VOTE_DATA_FILE, 'w', newline='', encoding='utf-8') as f:
            csv.writer(f).writerows(all_votes)
        return jsonify({'success': True})

    @app.route('/report', methods=['POST'])
    def report_item():
        data = request.json
        item_type, item_id, reporter = data['item_type'], int(data['item_id']), data['reporter_username']
        
        with open(REPORT_DATA_FILE, 'r', newline='', encoding='utf-8') as f:
            if any(row and row[0] == item_type and int(row[1]) == item_id and row[2] == reporter for row in csv.reader(f)):
                return jsonify({'success': False, 'message': 'You have already reported this content.'}), 409

        with open(REPORT_DATA_FILE, 'a', newline='', encoding='utf-8') as f:
            csv.writer(f).writerow([item_type, item_id, reporter])

        report_count = 0
        with open(REPORT_DATA_FILE, 'r', newline='', encoding='utf-8') as f:
            report_count = sum(1 for row in csv.reader(f) if row and row[0] == item_type and int(row[1]) == item_id)

        if report_count >= REPORT_THRESHOLD:
            return jsonify({'success': True, 'message': f'Content may be removed after reaching {REPORT_THRESHOLD} reports.', 'deleted': True})

        return jsonify({'success': True, 'message': 'Your report has been submitted.', 'deleted': False})

    @app.route('/notifications', methods=['GET'])
    def get_notifications():
        username = request.args.get('username')
        if not username:
            return jsonify({'message': 'Username required'}), 400
        notifications = []
        if os.path.exists(NOTIFICATIONS_DATA_FILE):
            with open(NOTIFICATIONS_DATA_FILE, 'r', newline='', encoding='utf-8') as f:
                for row in csv.DictReader(f):
                    if row['recipient_username'] == username:
                        row['is_read'] = row.get('is_read', 'False').lower() in ('true', '1')
                        notifications.append(row)
        notifications.sort(key=lambda x: x['timestamp'], reverse=True)
        return jsonify(notifications)

    @app.route('/notifications/mark-read', methods=['POST'])
    def mark_notifications_read():
        username = request.json.get('username')
        if not username:
            return jsonify({'message': 'Username required'}), 400
        rows = []
        updated = False
        with open(NOTIFICATIONS_DATA_FILE, 'r', newline='', encoding='utf-8') as f:
            reader = csv.reader(f)
            header = next(reader)
            rows.append(header)
            is_read_idx, recipient_idx = header.index('is_read'), header.index('recipient_username')
            for row in reader:
                if row[recipient_idx] == username and row[is_read_idx] == 'False':
                    row[is_read_idx] = 'True'
                    updated = True
                rows.append(row)
        if updated:
            with open(NOTIFICATIONS_DATA_FILE, 'w', newline='', encoding='utf-8') as f:
                csv.writer(f).writerows(rows)
        return jsonify({'success': True})

    return app

if __name__ == '__main__':
    initialize_data_files()
    app = create_app()
    app.run(host='0.0.0.0', port=5000)
