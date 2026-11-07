//
// Generated file, do not edit! Created by opp_msgtool 6.0 from BeaconEventMessage.msg.
//

// Disable warnings about unused variables, empty switch stmts, etc:
#ifdef _MSC_VER
#  pragma warning(disable:4101)
#  pragma warning(disable:4065)
#endif

#if defined(__clang__)
#  pragma clang diagnostic ignored "-Wshadow"
#  pragma clang diagnostic ignored "-Wconversion"
#  pragma clang diagnostic ignored "-Wunused-parameter"
#  pragma clang diagnostic ignored "-Wc++98-compat"
#  pragma clang diagnostic ignored "-Wunreachable-code-break"
#  pragma clang diagnostic ignored "-Wold-style-cast"
#elif defined(__GNUC__)
#  pragma GCC diagnostic ignored "-Wshadow"
#  pragma GCC diagnostic ignored "-Wconversion"
#  pragma GCC diagnostic ignored "-Wunused-parameter"
#  pragma GCC diagnostic ignored "-Wold-style-cast"
#  pragma GCC diagnostic ignored "-Wsuggest-attribute=noreturn"
#  pragma GCC diagnostic ignored "-Wfloat-conversion"
#endif

#include <iostream>
#include <sstream>
#include <memory>
#include <type_traits>
#include "BeaconEventMessage_m.h"

namespace omnetpp {

// Template pack/unpack rules. They are declared *after* a1l type-specific pack functions for multiple reasons.
// They are in the omnetpp namespace, to allow them to be found by argument-dependent lookup via the cCommBuffer argument

// Packing/unpacking an std::vector
template<typename T, typename A>
void doParsimPacking(omnetpp::cCommBuffer *buffer, const std::vector<T,A>& v)
{
    int n = v.size();
    doParsimPacking(buffer, n);
    for (int i = 0; i < n; i++)
        doParsimPacking(buffer, v[i]);
}

template<typename T, typename A>
void doParsimUnpacking(omnetpp::cCommBuffer *buffer, std::vector<T,A>& v)
{
    int n;
    doParsimUnpacking(buffer, n);
    v.resize(n);
    for (int i = 0; i < n; i++)
        doParsimUnpacking(buffer, v[i]);
}

// Packing/unpacking an std::list
template<typename T, typename A>
void doParsimPacking(omnetpp::cCommBuffer *buffer, const std::list<T,A>& l)
{
    doParsimPacking(buffer, (int)l.size());
    for (typename std::list<T,A>::const_iterator it = l.begin(); it != l.end(); ++it)
        doParsimPacking(buffer, (T&)*it);
}

template<typename T, typename A>
void doParsimUnpacking(omnetpp::cCommBuffer *buffer, std::list<T,A>& l)
{
    int n;
    doParsimUnpacking(buffer, n);
    for (int i = 0; i < n; i++) {
        l.push_back(T());
        doParsimUnpacking(buffer, l.back());
    }
}

// Packing/unpacking an std::set
template<typename T, typename Tr, typename A>
void doParsimPacking(omnetpp::cCommBuffer *buffer, const std::set<T,Tr,A>& s)
{
    doParsimPacking(buffer, (int)s.size());
    for (typename std::set<T,Tr,A>::const_iterator it = s.begin(); it != s.end(); ++it)
        doParsimPacking(buffer, *it);
}

template<typename T, typename Tr, typename A>
void doParsimUnpacking(omnetpp::cCommBuffer *buffer, std::set<T,Tr,A>& s)
{
    int n;
    doParsimUnpacking(buffer, n);
    for (int i = 0; i < n; i++) {
        T x;
        doParsimUnpacking(buffer, x);
        s.insert(x);
    }
}

// Packing/unpacking an std::map
template<typename K, typename V, typename Tr, typename A>
void doParsimPacking(omnetpp::cCommBuffer *buffer, const std::map<K,V,Tr,A>& m)
{
    doParsimPacking(buffer, (int)m.size());
    for (typename std::map<K,V,Tr,A>::const_iterator it = m.begin(); it != m.end(); ++it) {
        doParsimPacking(buffer, it->first);
        doParsimPacking(buffer, it->second);
    }
}

template<typename K, typename V, typename Tr, typename A>
void doParsimUnpacking(omnetpp::cCommBuffer *buffer, std::map<K,V,Tr,A>& m)
{
    int n;
    doParsimUnpacking(buffer, n);
    for (int i = 0; i < n; i++) {
        K k; V v;
        doParsimUnpacking(buffer, k);
        doParsimUnpacking(buffer, v);
        m[k] = v;
    }
}

// Default pack/unpack function for arrays
template<typename T>
void doParsimArrayPacking(omnetpp::cCommBuffer *b, const T *t, int n)
{
    for (int i = 0; i < n; i++)
        doParsimPacking(b, t[i]);
}

template<typename T>
void doParsimArrayUnpacking(omnetpp::cCommBuffer *b, T *t, int n)
{
    for (int i = 0; i < n; i++)
        doParsimUnpacking(b, t[i]);
}

// Default rule to prevent compiler from choosing base class' doParsimPacking() function
template<typename T>
void doParsimPacking(omnetpp::cCommBuffer *, const T& t)
{
    throw omnetpp::cRuntimeError("Parsim error: No doParsimPacking() function for type %s", omnetpp::opp_typename(typeid(t)));
}

template<typename T>
void doParsimUnpacking(omnetpp::cCommBuffer *, T& t)
{
    throw omnetpp::cRuntimeError("Parsim error: No doParsimUnpacking() function for type %s", omnetpp::opp_typename(typeid(t)));
}

}  // namespace omnetpp

namespace vanet_c1c2 {

Register_Class(BeaconEventMessage)

BeaconEventMessage::BeaconEventMessage(const char *name, short kind) : ::omnetpp::cPacket(name, kind)
{
}

BeaconEventMessage::BeaconEventMessage(const BeaconEventMessage& other) : ::omnetpp::cPacket(other)
{
    copy(other);
}

BeaconEventMessage::~BeaconEventMessage()
{
}

BeaconEventMessage& BeaconEventMessage::operator=(const BeaconEventMessage& other)
{
    if (this == &other) return *this;
    ::omnetpp::cPacket::operator=(other);
    copy(other);
    return *this;
}

void BeaconEventMessage::copy(const BeaconEventMessage& other)
{
    this->identityId = other.identityId;
    this->physId = other.physId;
    this->rsuId = other.rsuId;
    this->claimedX = other.claimedX;
    this->claimedY = other.claimedY;
    this->claimedSpeed = other.claimedSpeed;
    this->claimedHeading = other.claimedHeading;
    this->distToRsu = other.distToRsu;
    this->rssiDbm = other.rssiDbm;
    this->posTime = other.posTime;
    this->sequenceNumber = other.sequenceNumber;
    this->receptionTime = other.receptionTime;
    this->senderMacAddress = other.senderMacAddress;
}

void BeaconEventMessage::parsimPack(omnetpp::cCommBuffer *b) const
{
    ::omnetpp::cPacket::parsimPack(b);
    doParsimPacking(b,this->identityId);
    doParsimPacking(b,this->physId);
    doParsimPacking(b,this->rsuId);
    doParsimPacking(b,this->claimedX);
    doParsimPacking(b,this->claimedY);
    doParsimPacking(b,this->claimedSpeed);
    doParsimPacking(b,this->claimedHeading);
    doParsimPacking(b,this->distToRsu);
    doParsimPacking(b,this->rssiDbm);
    doParsimPacking(b,this->posTime);
    doParsimPacking(b,this->sequenceNumber);
    doParsimPacking(b,this->receptionTime);
    doParsimPacking(b,this->senderMacAddress);
}

void BeaconEventMessage::parsimUnpack(omnetpp::cCommBuffer *b)
{
    ::omnetpp::cPacket::parsimUnpack(b);
    doParsimUnpacking(b,this->identityId);
    doParsimUnpacking(b,this->physId);
    doParsimUnpacking(b,this->rsuId);
    doParsimUnpacking(b,this->claimedX);
    doParsimUnpacking(b,this->claimedY);
    doParsimUnpacking(b,this->claimedSpeed);
    doParsimUnpacking(b,this->claimedHeading);
    doParsimUnpacking(b,this->distToRsu);
    doParsimUnpacking(b,this->rssiDbm);
    doParsimUnpacking(b,this->posTime);
    doParsimUnpacking(b,this->sequenceNumber);
    doParsimUnpacking(b,this->receptionTime);
    doParsimUnpacking(b,this->senderMacAddress);
}

const char * BeaconEventMessage::getIdentityId() const
{
    return this->identityId.c_str();
}

void BeaconEventMessage::setIdentityId(const char * identityId)
{
    this->identityId = identityId;
}

const char * BeaconEventMessage::getPhysId() const
{
    return this->physId.c_str();
}

void BeaconEventMessage::setPhysId(const char * physId)
{
    this->physId = physId;
}

int BeaconEventMessage::getRsuId() const
{
    return this->rsuId;
}

void BeaconEventMessage::setRsuId(int rsuId)
{
    this->rsuId = rsuId;
}

double BeaconEventMessage::getClaimedX() const
{
    return this->claimedX;
}

void BeaconEventMessage::setClaimedX(double claimedX)
{
    this->claimedX = claimedX;
}

double BeaconEventMessage::getClaimedY() const
{
    return this->claimedY;
}

void BeaconEventMessage::setClaimedY(double claimedY)
{
    this->claimedY = claimedY;
}

double BeaconEventMessage::getClaimedSpeed() const
{
    return this->claimedSpeed;
}

void BeaconEventMessage::setClaimedSpeed(double claimedSpeed)
{
    this->claimedSpeed = claimedSpeed;
}

double BeaconEventMessage::getClaimedHeading() const
{
    return this->claimedHeading;
}

void BeaconEventMessage::setClaimedHeading(double claimedHeading)
{
    this->claimedHeading = claimedHeading;
}

double BeaconEventMessage::getDistToRsu() const
{
    return this->distToRsu;
}

void BeaconEventMessage::setDistToRsu(double distToRsu)
{
    this->distToRsu = distToRsu;
}

double BeaconEventMessage::getRssiDbm() const
{
    return this->rssiDbm;
}

void BeaconEventMessage::setRssiDbm(double rssiDbm)
{
    this->rssiDbm = rssiDbm;
}

double BeaconEventMessage::getPosTime() const
{
    return this->posTime;
}

void BeaconEventMessage::setPosTime(double posTime)
{
    this->posTime = posTime;
}

int BeaconEventMessage::getSequenceNumber() const
{
    return this->sequenceNumber;
}

void BeaconEventMessage::setSequenceNumber(int sequenceNumber)
{
    this->sequenceNumber = sequenceNumber;
}

::omnetpp::simtime_t BeaconEventMessage::getReceptionTime() const
{
    return this->receptionTime;
}

void BeaconEventMessage::setReceptionTime(::omnetpp::simtime_t receptionTime)
{
    this->receptionTime = receptionTime;
}

long BeaconEventMessage::getSenderMacAddress() const
{
    return this->senderMacAddress;
}

void BeaconEventMessage::setSenderMacAddress(long senderMacAddress)
{
    this->senderMacAddress = senderMacAddress;
}

class BeaconEventMessageDescriptor : public omnetpp::cClassDescriptor
{
  private:
    mutable const char **propertyNames;
    enum FieldConstants {
        FIELD_identityId,
        FIELD_physId,
        FIELD_rsuId,
        FIELD_claimedX,
        FIELD_claimedY,
        FIELD_claimedSpeed,
        FIELD_claimedHeading,
        FIELD_distToRsu,
        FIELD_rssiDbm,
        FIELD_posTime,
        FIELD_sequenceNumber,
        FIELD_receptionTime,
        FIELD_senderMacAddress,
    };
  public:
    BeaconEventMessageDescriptor();
    virtual ~BeaconEventMessageDescriptor();

    virtual bool doesSupport(omnetpp::cObject *obj) const override;
    virtual const char **getPropertyNames() const override;
    virtual const char *getProperty(const char *propertyName) const override;
    virtual int getFieldCount() const override;
    virtual const char *getFieldName(int field) const override;
    virtual int findField(const char *fieldName) const override;
    virtual unsigned int getFieldTypeFlags(int field) const override;
    virtual const char *getFieldTypeString(int field) const override;
    virtual const char **getFieldPropertyNames(int field) const override;
    virtual const char *getFieldProperty(int field, const char *propertyName) const override;
    virtual int getFieldArraySize(omnetpp::any_ptr object, int field) const override;
    virtual void setFieldArraySize(omnetpp::any_ptr object, int field, int size) const override;

    virtual const char *getFieldDynamicTypeString(omnetpp::any_ptr object, int field, int i) const override;
    virtual std::string getFieldValueAsString(omnetpp::any_ptr object, int field, int i) const override;
    virtual void setFieldValueAsString(omnetpp::any_ptr object, int field, int i, const char *value) const override;
    virtual omnetpp::cValue getFieldValue(omnetpp::any_ptr object, int field, int i) const override;
    virtual void setFieldValue(omnetpp::any_ptr object, int field, int i, const omnetpp::cValue& value) const override;

    virtual const char *getFieldStructName(int field) const override;
    virtual omnetpp::any_ptr getFieldStructValuePointer(omnetpp::any_ptr object, int field, int i) const override;
    virtual void setFieldStructValuePointer(omnetpp::any_ptr object, int field, int i, omnetpp::any_ptr ptr) const override;
};

Register_ClassDescriptor(BeaconEventMessageDescriptor)

BeaconEventMessageDescriptor::BeaconEventMessageDescriptor() : omnetpp::cClassDescriptor(omnetpp::opp_typename(typeid(vanet_c1c2::BeaconEventMessage)), "omnetpp::cPacket")
{
    propertyNames = nullptr;
}

BeaconEventMessageDescriptor::~BeaconEventMessageDescriptor()
{
    delete[] propertyNames;
}

bool BeaconEventMessageDescriptor::doesSupport(omnetpp::cObject *obj) const
{
    return dynamic_cast<BeaconEventMessage *>(obj)!=nullptr;
}

const char **BeaconEventMessageDescriptor::getPropertyNames() const
{
    if (!propertyNames) {
        static const char *names[] = {  nullptr };
        omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
        const char **baseNames = base ? base->getPropertyNames() : nullptr;
        propertyNames = mergeLists(baseNames, names);
    }
    return propertyNames;
}

const char *BeaconEventMessageDescriptor::getProperty(const char *propertyName) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    return base ? base->getProperty(propertyName) : nullptr;
}

int BeaconEventMessageDescriptor::getFieldCount() const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    return base ? 13+base->getFieldCount() : 13;
}

unsigned int BeaconEventMessageDescriptor::getFieldTypeFlags(int field) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldTypeFlags(field);
        field -= base->getFieldCount();
    }
    static unsigned int fieldTypeFlags[] = {
        FD_ISEDITABLE,    // FIELD_identityId
        FD_ISEDITABLE,    // FIELD_physId
        FD_ISEDITABLE,    // FIELD_rsuId
        FD_ISEDITABLE,    // FIELD_claimedX
        FD_ISEDITABLE,    // FIELD_claimedY
        FD_ISEDITABLE,    // FIELD_claimedSpeed
        FD_ISEDITABLE,    // FIELD_claimedHeading
        FD_ISEDITABLE,    // FIELD_distToRsu
        FD_ISEDITABLE,    // FIELD_rssiDbm
        FD_ISEDITABLE,    // FIELD_posTime
        FD_ISEDITABLE,    // FIELD_sequenceNumber
        FD_ISEDITABLE,    // FIELD_receptionTime
        FD_ISEDITABLE,    // FIELD_senderMacAddress
    };
    return (field >= 0 && field < 13) ? fieldTypeFlags[field] : 0;
}

const char *BeaconEventMessageDescriptor::getFieldName(int field) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldName(field);
        field -= base->getFieldCount();
    }
    static const char *fieldNames[] = {
        "identityId",
        "physId",
        "rsuId",
        "claimedX",
        "claimedY",
        "claimedSpeed",
        "claimedHeading",
        "distToRsu",
        "rssiDbm",
        "posTime",
        "sequenceNumber",
        "receptionTime",
        "senderMacAddress",
    };
    return (field >= 0 && field < 13) ? fieldNames[field] : nullptr;
}

int BeaconEventMessageDescriptor::findField(const char *fieldName) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    int baseIndex = base ? base->getFieldCount() : 0;
    if (strcmp(fieldName, "identityId") == 0) return baseIndex + 0;
    if (strcmp(fieldName, "physId") == 0) return baseIndex + 1;
    if (strcmp(fieldName, "rsuId") == 0) return baseIndex + 2;
    if (strcmp(fieldName, "claimedX") == 0) return baseIndex + 3;
    if (strcmp(fieldName, "claimedY") == 0) return baseIndex + 4;
    if (strcmp(fieldName, "claimedSpeed") == 0) return baseIndex + 5;
    if (strcmp(fieldName, "claimedHeading") == 0) return baseIndex + 6;
    if (strcmp(fieldName, "distToRsu") == 0) return baseIndex + 7;
    if (strcmp(fieldName, "rssiDbm") == 0) return baseIndex + 8;
    if (strcmp(fieldName, "posTime") == 0) return baseIndex + 9;
    if (strcmp(fieldName, "sequenceNumber") == 0) return baseIndex + 10;
    if (strcmp(fieldName, "receptionTime") == 0) return baseIndex + 11;
    if (strcmp(fieldName, "senderMacAddress") == 0) return baseIndex + 12;
    return base ? base->findField(fieldName) : -1;
}

const char *BeaconEventMessageDescriptor::getFieldTypeString(int field) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldTypeString(field);
        field -= base->getFieldCount();
    }
    static const char *fieldTypeStrings[] = {
        "string",    // FIELD_identityId
        "string",    // FIELD_physId
        "int",    // FIELD_rsuId
        "double",    // FIELD_claimedX
        "double",    // FIELD_claimedY
        "double",    // FIELD_claimedSpeed
        "double",    // FIELD_claimedHeading
        "double",    // FIELD_distToRsu
        "double",    // FIELD_rssiDbm
        "double",    // FIELD_posTime
        "int",    // FIELD_sequenceNumber
        "omnetpp::simtime_t",    // FIELD_receptionTime
        "long",    // FIELD_senderMacAddress
    };
    return (field >= 0 && field < 13) ? fieldTypeStrings[field] : nullptr;
}

const char **BeaconEventMessageDescriptor::getFieldPropertyNames(int field) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldPropertyNames(field);
        field -= base->getFieldCount();
    }
    switch (field) {
        default: return nullptr;
    }
}

const char *BeaconEventMessageDescriptor::getFieldProperty(int field, const char *propertyName) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldProperty(field, propertyName);
        field -= base->getFieldCount();
    }
    switch (field) {
        default: return nullptr;
    }
}

int BeaconEventMessageDescriptor::getFieldArraySize(omnetpp::any_ptr object, int field) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldArraySize(object, field);
        field -= base->getFieldCount();
    }
    BeaconEventMessage *pp = omnetpp::fromAnyPtr<BeaconEventMessage>(object); (void)pp;
    switch (field) {
        default: return 0;
    }
}

void BeaconEventMessageDescriptor::setFieldArraySize(omnetpp::any_ptr object, int field, int size) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount()){
            base->setFieldArraySize(object, field, size);
            return;
        }
        field -= base->getFieldCount();
    }
    BeaconEventMessage *pp = omnetpp::fromAnyPtr<BeaconEventMessage>(object); (void)pp;
    switch (field) {
        default: throw omnetpp::cRuntimeError("Cannot set array size of field %d of class 'BeaconEventMessage'", field);
    }
}

const char *BeaconEventMessageDescriptor::getFieldDynamicTypeString(omnetpp::any_ptr object, int field, int i) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldDynamicTypeString(object,field,i);
        field -= base->getFieldCount();
    }
    BeaconEventMessage *pp = omnetpp::fromAnyPtr<BeaconEventMessage>(object); (void)pp;
    switch (field) {
        default: return nullptr;
    }
}

std::string BeaconEventMessageDescriptor::getFieldValueAsString(omnetpp::any_ptr object, int field, int i) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldValueAsString(object,field,i);
        field -= base->getFieldCount();
    }
    BeaconEventMessage *pp = omnetpp::fromAnyPtr<BeaconEventMessage>(object); (void)pp;
    switch (field) {
        case FIELD_identityId: return oppstring2string(pp->getIdentityId());
        case FIELD_physId: return oppstring2string(pp->getPhysId());
        case FIELD_rsuId: return long2string(pp->getRsuId());
        case FIELD_claimedX: return double2string(pp->getClaimedX());
        case FIELD_claimedY: return double2string(pp->getClaimedY());
        case FIELD_claimedSpeed: return double2string(pp->getClaimedSpeed());
        case FIELD_claimedHeading: return double2string(pp->getClaimedHeading());
        case FIELD_distToRsu: return double2string(pp->getDistToRsu());
        case FIELD_rssiDbm: return double2string(pp->getRssiDbm());
        case FIELD_posTime: return double2string(pp->getPosTime());
        case FIELD_sequenceNumber: return long2string(pp->getSequenceNumber());
        case FIELD_receptionTime: return simtime2string(pp->getReceptionTime());
        case FIELD_senderMacAddress: return long2string(pp->getSenderMacAddress());
        default: return "";
    }
}

void BeaconEventMessageDescriptor::setFieldValueAsString(omnetpp::any_ptr object, int field, int i, const char *value) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount()){
            base->setFieldValueAsString(object, field, i, value);
            return;
        }
        field -= base->getFieldCount();
    }
    BeaconEventMessage *pp = omnetpp::fromAnyPtr<BeaconEventMessage>(object); (void)pp;
    switch (field) {
        case FIELD_identityId: pp->setIdentityId((value)); break;
        case FIELD_physId: pp->setPhysId((value)); break;
        case FIELD_rsuId: pp->setRsuId(string2long(value)); break;
        case FIELD_claimedX: pp->setClaimedX(string2double(value)); break;
        case FIELD_claimedY: pp->setClaimedY(string2double(value)); break;
        case FIELD_claimedSpeed: pp->setClaimedSpeed(string2double(value)); break;
        case FIELD_claimedHeading: pp->setClaimedHeading(string2double(value)); break;
        case FIELD_distToRsu: pp->setDistToRsu(string2double(value)); break;
        case FIELD_rssiDbm: pp->setRssiDbm(string2double(value)); break;
        case FIELD_posTime: pp->setPosTime(string2double(value)); break;
        case FIELD_sequenceNumber: pp->setSequenceNumber(string2long(value)); break;
        case FIELD_receptionTime: pp->setReceptionTime(string2simtime(value)); break;
        case FIELD_senderMacAddress: pp->setSenderMacAddress(string2long(value)); break;
        default: throw omnetpp::cRuntimeError("Cannot set field %d of class 'BeaconEventMessage'", field);
    }
}

omnetpp::cValue BeaconEventMessageDescriptor::getFieldValue(omnetpp::any_ptr object, int field, int i) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldValue(object,field,i);
        field -= base->getFieldCount();
    }
    BeaconEventMessage *pp = omnetpp::fromAnyPtr<BeaconEventMessage>(object); (void)pp;
    switch (field) {
        case FIELD_identityId: return pp->getIdentityId();
        case FIELD_physId: return pp->getPhysId();
        case FIELD_rsuId: return pp->getRsuId();
        case FIELD_claimedX: return pp->getClaimedX();
        case FIELD_claimedY: return pp->getClaimedY();
        case FIELD_claimedSpeed: return pp->getClaimedSpeed();
        case FIELD_claimedHeading: return pp->getClaimedHeading();
        case FIELD_distToRsu: return pp->getDistToRsu();
        case FIELD_rssiDbm: return pp->getRssiDbm();
        case FIELD_posTime: return pp->getPosTime();
        case FIELD_sequenceNumber: return pp->getSequenceNumber();
        case FIELD_receptionTime: return pp->getReceptionTime().dbl();
        case FIELD_senderMacAddress: return (omnetpp::intval_t)(pp->getSenderMacAddress());
        default: throw omnetpp::cRuntimeError("Cannot return field %d of class 'BeaconEventMessage' as cValue -- field index out of range?", field);
    }
}

void BeaconEventMessageDescriptor::setFieldValue(omnetpp::any_ptr object, int field, int i, const omnetpp::cValue& value) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount()){
            base->setFieldValue(object, field, i, value);
            return;
        }
        field -= base->getFieldCount();
    }
    BeaconEventMessage *pp = omnetpp::fromAnyPtr<BeaconEventMessage>(object); (void)pp;
    switch (field) {
        case FIELD_identityId: pp->setIdentityId(value.stringValue()); break;
        case FIELD_physId: pp->setPhysId(value.stringValue()); break;
        case FIELD_rsuId: pp->setRsuId(omnetpp::checked_int_cast<int>(value.intValue())); break;
        case FIELD_claimedX: pp->setClaimedX(value.doubleValue()); break;
        case FIELD_claimedY: pp->setClaimedY(value.doubleValue()); break;
        case FIELD_claimedSpeed: pp->setClaimedSpeed(value.doubleValue()); break;
        case FIELD_claimedHeading: pp->setClaimedHeading(value.doubleValue()); break;
        case FIELD_distToRsu: pp->setDistToRsu(value.doubleValue()); break;
        case FIELD_rssiDbm: pp->setRssiDbm(value.doubleValue()); break;
        case FIELD_posTime: pp->setPosTime(value.doubleValue()); break;
        case FIELD_sequenceNumber: pp->setSequenceNumber(omnetpp::checked_int_cast<int>(value.intValue())); break;
        case FIELD_receptionTime: pp->setReceptionTime(value.doubleValue()); break;
        case FIELD_senderMacAddress: pp->setSenderMacAddress(omnetpp::checked_int_cast<long>(value.intValue())); break;
        default: throw omnetpp::cRuntimeError("Cannot set field %d of class 'BeaconEventMessage'", field);
    }
}

const char *BeaconEventMessageDescriptor::getFieldStructName(int field) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldStructName(field);
        field -= base->getFieldCount();
    }
    switch (field) {
        default: return nullptr;
    };
}

omnetpp::any_ptr BeaconEventMessageDescriptor::getFieldStructValuePointer(omnetpp::any_ptr object, int field, int i) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldStructValuePointer(object, field, i);
        field -= base->getFieldCount();
    }
    BeaconEventMessage *pp = omnetpp::fromAnyPtr<BeaconEventMessage>(object); (void)pp;
    switch (field) {
        default: return omnetpp::any_ptr(nullptr);
    }
}

void BeaconEventMessageDescriptor::setFieldStructValuePointer(omnetpp::any_ptr object, int field, int i, omnetpp::any_ptr ptr) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount()){
            base->setFieldStructValuePointer(object, field, i, ptr);
            return;
        }
        field -= base->getFieldCount();
    }
    BeaconEventMessage *pp = omnetpp::fromAnyPtr<BeaconEventMessage>(object); (void)pp;
    switch (field) {
        default: throw omnetpp::cRuntimeError("Cannot set field %d of class 'BeaconEventMessage'", field);
    }
}

}  // namespace vanet_c1c2

namespace omnetpp {

}  // namespace omnetpp

