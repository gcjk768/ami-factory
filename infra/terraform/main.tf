data "aws_caller_identity" "current" {}

data "aws_availability_zones" "available" {
  state = "available"
}

# Network for builders and test instances: one public subnet, no NAT gateway
# (cost). An instance gets a public IP at launch and has no inbound rule.
# The pipeline talks to it through SSM only.
resource "aws_vpc" "build" {
  cidr_block           = var.vpc_cidr
  enable_dns_support   = true
  enable_dns_hostnames = true

  tags = {
    Name = "${var.project_name}-build"
  }
}

resource "aws_internet_gateway" "build" {
  vpc_id = aws_vpc.build.id

  tags = {
    Name = "${var.project_name}-build"
  }
}

resource "aws_subnet" "build" {
  vpc_id                  = aws_vpc.build.id
  cidr_block              = var.vpc_cidr
  availability_zone       = data.aws_availability_zones.available.names[0]
  map_public_ip_on_launch = false

  tags = {
    Name = "${var.project_name}-build"
  }
}

resource "aws_route_table" "build" {
  vpc_id = aws_vpc.build.id

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.build.id
  }

  tags = {
    Name = "${var.project_name}-build"
  }
}

resource "aws_route_table_association" "build" {
  subnet_id      = aws_subnet.build.id
  route_table_id = aws_route_table.build.id
}

# The default security group of the VPC allows nothing.
resource "aws_default_security_group" "build" {
  vpc_id = aws_vpc.build.id
}

resource "aws_security_group" "instance" {
  name        = "${var.project_name}-instance"
  description = "Builders and test instances. No inbound rule."
  vpc_id      = aws_vpc.build.id

  tags = {
    Name = "${var.project_name}-instance"
  }
}

# Accepted finding: a builder downloads packages from public repositories and
# there is no NAT gateway or proxy (cost). The rule permits one port only.
#trivy:ignore:AWS-0104
resource "aws_vpc_security_group_egress_rule" "https" {
  security_group_id = aws_security_group.instance.id
  description       = "HTTPS to SSM, S3 and package repositories"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
  cidr_ipv4         = "0.0.0.0/0"
}

# Accepted finding: a builder downloads packages from public repositories and
# there is no NAT gateway or proxy (cost). The rule permits one port only.
#trivy:ignore:AWS-0104
resource "aws_vpc_security_group_egress_rule" "http" {
  security_group_id = aws_security_group.instance.id
  description       = "HTTP to package repositories"
  ip_protocol       = "tcp"
  from_port         = 80
  to_port           = 80
  cidr_ipv4         = "0.0.0.0/0"
}
