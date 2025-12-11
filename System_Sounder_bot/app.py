from flask import Flask, render_template, request, jsonify

app = Flask(__name__)

# URL бота для приёма заявок
BOT_NOTIFY_URL = "http://localhost:8001/notify"

import requests

@app.route('/')
def index():
    return render_template('index.html')


@app.route('/submit', methods=['POST'])
def submit_form():
    try:
        # Получаем данные — поддерживаем и form, и JSON
        if request.is_json:
            data = request.get_json()
        else:
            data = {
                "fio": request.form.get('fio', ''),
                "phone": request.form.get('phone', ''),
                "email": request.form.get('email', ''),
                "course": request.form.get('course', '')
            }

        # Очищаем и проверяем
        clean_data = {k: v.strip() if isinstance(v, str) else v for k, v in data.items()}

        required = ['fio', 'phone', 'email', 'course']
        if not all(clean_data.get(k) for k in required):
            missing = [k for k in required if not clean_data.get(k)]
            return jsonify({"error": f"Обязательные поля не заполнены: {', '.join(missing)}"}), 400

        # Отправляем в бота
        response = requests.post(BOT_NOTIFY_URL, json=clean_data, timeout=5)
        if response.status_code == 200:
            return jsonify({"message": "Заявка отправлена! Администраторы скоро свяжутся."})
        else:
            return jsonify({"error": f"Ошибка бота: {response.text}"}), 500

    except requests.exceptions.ConnectionError:
        return jsonify({"error": "Бот не запущен. Запустите bot.py!"}), 500
    except Exception as e:
        return jsonify({"error": f"Внутренняя ошибка: {str(e)}"}), 500

if __name__ == '__main__':
    print("Flask-сайт запущен на http://localhost:5000")
    app.run(debug=True, port=5000)