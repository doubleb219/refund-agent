# Dev-mode image: runs the Vite dev server for the admin dashboard on :5174.
# For production you'd build static assets and serve via nginx (see README).
FROM node:20-alpine

WORKDIR /app
COPY package*.json ./
RUN npm install
COPY . .

EXPOSE 5174
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]
