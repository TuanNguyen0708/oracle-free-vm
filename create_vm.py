"""Retry OCI LaunchInstance until Always Free A1.Flex capacity appears.

Reads ~/.oci/config (profile DEFAULT). Run:  python create_vm.py
Idea from github.com/hitrov/oci-arm-host-capacity (archived), rewritten with the official `oci` SDK.
"""
import os, sys, time, random, urllib.request, urllib.parse
import oci

SHAPE = "VM.Standard.A1.Flex"
OCPUS = float(os.getenv("OCPUS", 4))
MEMORY_GB = float(os.getenv("MEMORY_GB", 24))
NAME = os.getenv("VM_NAME", "vps-oracle-1996")
INTERVAL = int(os.getenv("INTERVAL", 60))          # seconds between attempts
SSH_KEY_FILE = os.path.expanduser(os.getenv("SSH_KEY_FILE", os.path.join(os.path.dirname(os.path.abspath(__file__)), "ssh_key_from_console.pub")))
VCN_NAME = "vps-oracle-1996"
BOOT_GB, BOOT_VPU = 200, 10  # Always Free cap: 200 GB total block storage
TG_TOKEN, TG_CHAT = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")

cfg = oci.config.from_file()
oci.config.validate_config(cfg)
tenancy = cfg["tenancy"]  # root compartment
compute = oci.core.ComputeClient(cfg)
net = oci.core.VirtualNetworkClient(cfg)
idc = oci.identity.IdentityClient(cfg)


def log(msg, tg=False):
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    formatted_msg = f"[{timestamp}] [{NAME}] {msg}"

    # Console
    print(formatted_msg, flush=True)

    # Telegram: send ALL logs, ignore tg flag
    if TG_TOKEN and TG_CHAT:
        try:
            payload = urllib.parse.urlencode({
                "chat_id": TG_CHAT,
                "text": formatted_msg
            }).encode()

            req = urllib.request.Request(
                f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage",
                data=payload,
                method="POST"
            )

            with urllib.request.urlopen(req, timeout=10) as response:
                response.read()

        except Exception as e:
            print(
                f"[{timestamp}] [Telegram Error] {e}",
                flush=True
            )



def die(msg):
    log(msg, tg=True)
    sys.exit(msg)


def get_or_create_subnet():
    vcns = net.list_vcns(tenancy, display_name=VCN_NAME).data
    if vcns:
        vcn = vcns[0]
    else:
        log("Creating VCN + internet gateway + public subnet", tg=True)
        vcn = net.create_vcn(oci.core.models.CreateVcnDetails(
            compartment_id=tenancy, display_name=VCN_NAME, cidr_blocks=["10.0.0.0/16"])).data
        oci.wait_until(net, net.get_vcn(vcn.id), "lifecycle_state", "AVAILABLE")
        igw = net.create_internet_gateway(oci.core.models.CreateInternetGatewayDetails(
            compartment_id=tenancy, vcn_id=vcn.id, is_enabled=True, display_name="igw")).data
        oci.wait_until(net, net.get_internet_gateway(igw.id), "lifecycle_state", "AVAILABLE")
        net.update_route_table(vcn.default_route_table_id, oci.core.models.UpdateRouteTableDetails(
            route_rules=[oci.core.models.RouteRule(destination="0.0.0.0/0", network_entity_id=igw.id)]))
    subnets = net.list_subnets(tenancy, vcn_id=vcn.id).data
    if subnets:
        return subnets[0].id
    # default security list already allows inbound SSH (22) and all outbound
    sn = net.create_subnet(oci.core.models.CreateSubnetDetails(
        compartment_id=tenancy, vcn_id=vcn.id, cidr_block="10.0.0.0/24",
        display_name="public-subnet", prohibit_public_ip_on_vnic=False)).data
    oci.wait_until(net, net.get_subnet(sn.id), "lifecycle_state", "AVAILABLE")
    return sn.id


def latest_ubuntu_image():
    imgs = compute.list_images(tenancy, operating_system="Canonical Ubuntu",
                               shape=SHAPE,
                               sort_by="TIMECREATED", sort_order="DESC").data
    imgs = [i for i in imgs if "24.04-Minimal-aarch64" in i.display_name]
    if not imgs:
        die("No Ubuntu 24.04 Minimal aarch64 image found")
    return imgs[0].id


def existing_a1():
    return [i for i in compute.list_instances(tenancy).data
            if i.shape == SHAPE and i.lifecycle_state not in ("TERMINATED", "TERMINATING")]


def main():
    if existing_a1():
        log(f"An A1 instance already exists: {existing_a1()[0].display_name}. Nothing to do.", tg=True)
        return
    ad = idc.list_availability_domains(tenancy).data[0].name
    subnet_id = get_or_create_subnet()
    image_id = latest_ubuntu_image()
    with open(SSH_KEY_FILE) as f:
        ssh_key = f.read().strip()
    details = oci.core.models.LaunchInstanceDetails(
        compartment_id=tenancy, availability_domain=ad, display_name=NAME, shape=SHAPE,
        shape_config=oci.core.models.LaunchInstanceShapeConfigDetails(ocpus=OCPUS, memory_in_gbs=MEMORY_GB),
        source_details=oci.core.models.InstanceSourceViaImageDetails(
            image_id=image_id, boot_volume_size_in_gbs=BOOT_GB, boot_volume_vpus_per_gb=BOOT_VPU),
        create_vnic_details=oci.core.models.CreateVnicDetails(subnet_id=subnet_id, assign_public_ip=True),
        metadata={"ssh_authorized_keys": ssh_key})
    log(f"Started. AD={ad} shape={SHAPE} {OCPUS} OCPU/{MEMORY_GB} GB, retry every {INTERVAL}s", tg=True)

    attempt, wait = 0, INTERVAL
    while True:
        attempt += 1
        try:
            inst = compute.launch_instance(details).data
            break
        except oci.exceptions.ServiceError as e:
            hourly = attempt % 60 == 1  # Telegram heartbeat: 1st attempt, then ~hourly
            if e.status == 429:
                wait = min(wait * 2, 600)  # back off on rate limit
                log(f"#{attempt} TooManyRequests, waiting {wait}s", tg=hourly)
            elif "capacity" in (e.message or "").lower():
                wait = INTERVAL
                log(f"#{attempt} Out of capacity", tg=hourly)
            elif e.status == 400 and "LimitExceeded" in (e.code or ""):
                die(f"Free limit reached: {e.message}")
            else:
                log(f"#{attempt} {e.status} {e.code}: {e.message}", tg=hourly)
                wait = INTERVAL
        time.sleep(wait + random.randint(0, 10))

    log(f"LAUNCHED {inst.display_name} {inst.id}, waiting for RUNNING...", tg=True)
    oci.wait_until(compute, compute.get_instance(inst.id), "lifecycle_state", "RUNNING", max_wait_seconds=900)
    vnic_id = compute.list_vnic_attachments(tenancy, instance_id=inst.id).data[0].vnic_id
    ip = net.get_vnic(vnic_id).data.public_ip
    log(f"RUNNING. SSH: ssh ubuntu@{ip}", tg=True)


if __name__ == "__main__":
    while True:
        try:
            main()
            break
        except Exception as e:
            if getattr(e, "status", None) not in (401, 429, 500, 503):
                log(f"Crashed: {e!r}", tg=True)
                raise
            # 401 shows up intermittently right after a Free Tier -> PAYG upgrade
            log(f"setup {e.status} {e.code}, retrying in 60s")
            time.sleep(60)
