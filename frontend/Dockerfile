FROM node:20 AS build

WORKDIR /app

COPY package*.json ./

# Disable strict SSL inside container
RUN npm config set strict-ssl false

RUN npm install

COPY . .

RUN rm -rf node_modules package-lock.json

RUN npm config set strict-ssl false

RUN npm install

RUN npm run build

FROM nginx:alpine

COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]