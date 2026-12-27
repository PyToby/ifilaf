from website import create_app

#render: https://ifilaf-vgfy.onrender.com/

app = create_app()

if __name__ == "__main__":
    with app.app_context():
        app.run(debug=True)