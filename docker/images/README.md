# 镜像文件存放目录

本目录用于存放 docker save 导出的镜像归档（.tar / .tar.gz），
便于在无外网或内网隔离的生产机上离线部署本项目。

## 本机生成（已配置镜像加速，可直连拉取）

    docker pull python:3.12-slim
    docker pull mysql:8.0
    docker save -o docker\images\python-3.12-slim.tar python:3.12-slim
    docker save -o docker\images\mysql-8.0.tar mysql:8.0

## 在目标机器上导入

    docker load -i docker\images\python-3.12-slim.tar
    docker load -i docker\images\mysql-8.0.tar

## 说明

- 镜像来源为 Docker Hub，本机 Docker Desktop 已配置镜像加速：
  docker.m.daocloud.io / docker.1ms.run / docker.xuanyuan.me
- 目录下的 *.tar 与 *.tar.gz 体积很大（数百 MB 到 GB），已在 .gitignore 中忽略，
  不要把镜像文件提交到版本库；生产机之间用移动介质或内网文件服务传递。
- 若目标机器无法访问 Docker Hub，先 docker load 再执行 docker compose up，
  compose 会直接使用本地已有镜像，不会重新拉取。
