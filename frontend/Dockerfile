# Dev-mode image: runs the Vite dev server (fast iteration for the take-home demo).
# For production you'd build static assets and serve via nginx (see README scaling notes).
FROM node:20-alpine

WORKDIR /app
COPY package*.json ./
RUN npm install
COPY . .

EXPOSE 5173
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]
